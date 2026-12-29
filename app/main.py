import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictBool
from starlette.concurrency import run_in_threadpool
from starlette.middleware.authentication import AuthenticationMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .security import LocalAuthentication, RequestPolicy, actor, authorize, origins, router
from .storage import receive_file, validate_media, source_path, purge, erase_files
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .config import get_settings
from .db import Access, Account, AudioClip, Consultation, GeneratedDraft, ReviewedNote, ProcessingRun, ReviewVersion, Workspace, SessionLocal, init_db
from .demo import transcript_for
from .audio import AudioError, decode
from .models import CHECKPOINTS, ModelUnavailable, check_config, infer, model_status
from .versions import approval, publish, review, snapshot
from .schemas import AudioClipOut, ConsultationCreate, ConsultationOut, ReviewUpdate, TranscriptOut

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    erase_files()
    yield


app = FastAPI(title="MediScribe-MR API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
app.add_middleware(RequestPolicy)
app.add_middleware(AuthenticationMiddleware, backend=LocalAuthentication())
app.add_middleware(CORSMiddleware, allow_origins=origins(), allow_credentials=True,
                   allow_methods=["GET","POST","PUT","DELETE"], allow_headers=["Content-Type","X-Revision","X-MediScribe"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Invalid or missing request fields."}, status_code=422)


def head(db, cid, revision=None, write=False, owner=False):
    # Explicit BEGIN also makes a multi-query GET a consistent snapshot on SQLite.
    db.connection().exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
    authorize(db, cid, owner)
    state = db.get(Workspace, cid)
    if not state:
        raise HTTPException(404, "Consultation not found")
    if revision is not None and revision != state.revision:
        raise HTTPException(409, "This consultation changed. Reload the latest revision before continuing.")
    return state


def source_changed(state):
    state.revision += 1
    state.needs_processing = True


def db_session(request: Request):
    db = SessionLocal(info={"actor": actor(request), "scope": request.scope})
    try:
        yield db
    finally:
        db.close()


# Keep the app usable by ASGI test clients that do not enter the lifespan context.
init_db()


@app.get("/health")
def health():
    settings = get_settings()
    return {"status": "ok", "demo_mode": settings.demo_mode, "device": settings.resolved_device,
            "models": {name: ({"available": False, "reason": "demo_mode_enabled"}
                              if settings.demo_mode else model_status(name)) for name in CHECKPOINTS}}


@app.post("/consultations", response_model=ConsultationOut)
def create_consultation(payload: ConsultationCreate, db: Session = Depends(db_session)):
    row = Consultation(title=payload.title)
    db.add(row); db.flush()
    db.add(Workspace(consultation_id=row.id))
    db.add(Access(consultation_id=row.id, account_id=db.info["actor"], owner=True))
    db.info["scope"]["audit_target"] = row.id
    db.commit(); db.refresh(row)
    return row


@app.get("/consultations", response_model=list[ConsultationOut])
def list_consultations(db: Session = Depends(db_session)):
    rows = db.query(Consultation).join(Access).filter(Access.account_id == db.info["actor"]).order_by(Consultation.created_at.desc()).all()
    reviewed = {r.id: approval(db, db.get(Workspace, r.id)) for r in rows}
    return [{"id": row.id, "title": row.title, "created_at": row.created_at, "status": "approved" if reviewed.get(row.id, False) else "pending"} for row in rows]


@app.post("/demo/consultation", response_model=ConsultationOut)
def create_demo_consultation(db: Session = Depends(db_session)):
    if not get_settings().demo_mode:
        raise HTTPException(409, "Demonstration mode is disabled")
    row = Consultation(title="Demo · Marathi symptom review")
    db.add(row); db.flush()
    db.add(Workspace(consultation_id=row.id))
    db.add(Access(consultation_id=row.id, account_id=db.info["actor"], owner=True))
    db.info["scope"]["audit_target"] = row.id
    db.add(AudioClip(consultation_id=row.id, speaker_role="patient", original_filename="fictional-marathi-fixture.webm", path="demo://fictional"))
    db.commit(); db.refresh(row)
    return row


@app.post("/consultations/{consultation_id}/clips", response_model=AudioClipOut)
async def upload_clip(consultation_id: str, speaker_role: str, request: Request, x_revision: int = Header(...),
                      db: Session = Depends(db_session)):
    head(db, consultation_id, x_revision, owner=True)
    db.rollback()
    if speaker_role not in {"doctor", "patient"}:
        raise HTTPException(422, "Invalid speaker role.")
    clip_id = str(uuid4())
    target, filename = await receive_file(request, clip_id)
    try:
        await run_in_threadpool(validate_media, target)
        state = head(db, consultation_id, x_revision, write=True, owner=True)
        row = AudioClip(id=clip_id, consultation_id=consultation_id, speaker_role=speaker_role,
                        original_filename=filename, path=str(target))
        source_changed(state)
        db.add(row)
        db.commit()
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return row


@app.get("/consultations/{consultation_id}/clips", response_model=list[AudioClipOut])
def list_clips(consultation_id: str, db: Session = Depends(db_session)):
    head(db, consultation_id)
    return db.query(AudioClip).filter_by(consultation_id=consultation_id).order_by(AudioClip.created_at.asc()).all()


@app.get("/clips/{clip_id}/audio")
def stream_clip(clip_id: str, db: Session = Depends(db_session)):
    clip = db.get(AudioClip, clip_id)
    if not clip:
        raise HTTPException(404, "Resource unavailable.")
    authorize(db, clip.consultation_id)
    if clip.path.startswith("demo://") or not source_path(clip).is_file():
        raise HTTPException(404, "Audio content is not available for this demonstration fixture")
    media_type = mimetypes.guess_type(clip.original_filename)[0] or "application/octet-stream"
    return FileResponse(clip.path, media_type=media_type, filename=clip.original_filename, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.delete("/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: str, x_revision: int = Header(...), db: Session = Depends(db_session)):
    db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    clip = db.get(AudioClip, clip_id)
    if not clip:
        raise HTTPException(404, "Resource unavailable.")
    authorize(db, clip.consultation_id, owner=True)
    state = db.get(Workspace, clip.consultation_id)
    if state.revision != x_revision:
        raise HTTPException(409, "This consultation changed. Reload before deleting a clip.")
    source_changed(state)
    purge(db, clip)
    db.commit()
    if not erase_files():
        raise HTTPException(503, "Access removed. Local file erasure pending. Restart and verify storage.")


@app.post("/consultations/{consultation_id}/process")
def process_consultation(consultation_id: str, x_revision: int = Header(...), db: Session = Depends(db_session)):
    head(db, consultation_id, x_revision, owner=True)
    clips = db.query(AudioClip).filter_by(consultation_id=consultation_id).order_by(AudioClip.created_at).all()
    if not clips:
        raise HTTPException(404, "No audio clips found")
    db.expunge_all()
    db.commit()
    settings = get_settings()
    outputs = []
    for clip in clips:
        if not settings.demo_mode:
            if clip.path.startswith("demo://"):
                raise HTTPException(409, "Demo fixtures cannot be used in real mode.")
            try:
                audio = decode(source_path(clip))
                for name in CHECKPOINTS:
                    check_config(name)
            except AudioError as exc:
                raise HTTPException(422, "Audio decoding failed.") from None
            except ModelUnavailable as exc:
                raise HTTPException(503, "Model unavailable. Check local configuration and model review.") from None
        for model_name in CHECKPOINTS:
            try:
                text = transcript_for(model_name) if settings.demo_mode else infer(model_name, audio)[0]
                is_demo = settings.demo_mode
            except ModelUnavailable as exc:
                raise HTTPException(503, "Model unavailable. Check local configuration and model review.") from None
            outputs.append(dict(model=model_name, transcript=text, is_demo=is_demo, clip_id=clip.id,
                                speaker_role=clip.speaker_role))
    state = head(db, consultation_id, x_revision, write=True, owner=True)
    state.revision += 1
    publish(db, state, outputs)
    result = snapshot(db, state)
    result["owner"] = authorize(db, consultation_id).owner
    db.commit()
    return result


@app.get("/consultations/{consultation_id}/transcripts", response_model=list[TranscriptOut])
def transcripts(consultation_id: str, db: Session = Depends(db_session)):
    return snapshot(db, head(db, consultation_id))["transcripts"]


@app.get("/consultations/{consultation_id}/notes")
def notes(consultation_id: str, db: Session = Depends(db_session)):
    data = snapshot(db, head(db, consultation_id))
    data["owner"] = authorize(db, consultation_id).owner
    return data


@app.get("/consultations/{consultation_id}/history")
def history(consultation_id: str, db: Session = Depends(db_session)):
    head(db, consultation_id)
    versions = []
    for run in db.query(ProcessingRun).filter_by(consultation_id=consultation_id).order_by(ProcessingRun.revision):
        versions.append(dict(run=run, draft=db.get(GeneratedDraft, run.id),
                             reviews=db.query(ReviewVersion).filter_by(run_id=run.id).order_by(ReviewVersion.revision, ReviewVersion.created_at).all()))
    return versions


@app.put("/consultations/{consultation_id}/notes/review")
def review_notes(consultation_id: str, payload: ReviewUpdate, db: Session = Depends(db_session)):
    state = head(db, consultation_id, payload.revision, write=True)
    if state.needs_processing or not state.run_id or state.run_id != payload.run_id:
        raise HTTPException(409, "Source clips or run changed. Reload and process the current clips.")
    try:
        review(db, state, payload)
        db.info["scope"]["audit_event"] = "approve" if payload.approved else "edit"
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    result = snapshot(db, state)
    result["owner"] = authorize(db, consultation_id).owner
    db.commit()
    return result



class Grant(BaseModel):
    username: str = Field(pattern=r"^[a-z0-9_-]{3,32}$")
    enabled: StrictBool


@app.get("/consultations/{consultation_id}/reviewers")
def reviewers(consultation_id: str, db: Session = Depends(db_session)):
    head(db, consultation_id, owner=True)
    return [a.username for a in db.query(Account).join(Access).filter(
        Access.consultation_id == consultation_id, Access.owner.is_(False))]


@app.get("/consultations/{consultation_id}/access")
def access_status(consultation_id: str, db: Session = Depends(db_session)):
    return {"revision": head(db, consultation_id).revision}


@app.put("/consultations/{consultation_id}/reviewers")
def grant(consultation_id: str, payload: Grant, db: Session = Depends(db_session)):
    head(db, consultation_id, write=True, owner=True)
    user = db.query(Account).filter_by(username=payload.username).first()
    if not user or user.id == db.info["actor"]:
        raise HTTPException(422, "Choose another existing local account.")
    existing = db.get(Access, (consultation_id, user.id))
    if payload.enabled and not existing:
        db.add(Access(consultation_id=consultation_id, account_id=user.id, owner=False))
    if not payload.enabled and existing and not existing.owner:
        db.delete(existing)
    db.info["scope"]["audit_event"] = "grant_reviewer" if payload.enabled else "revoke_reviewer"
    db.commit()
    return {"enabled": payload.enabled}


@app.get("/consultations/{consultation_id}/export")
def export(consultation_id: str, revision: int, db: Session = Depends(db_session)):
    data = snapshot(db, head(db, consultation_id, revision))
    return {k: data[k] for k in ("revision", "approved", "approved_text", "review_id")}


@app.delete("/consultations/{consultation_id}", status_code=204)
def delete_consultation(consultation_id: str, x_revision: int = Header(...), db: Session = Depends(db_session)):
    state = head(db, consultation_id, x_revision, write=True, owner=True)
    for clip in db.query(AudioClip).filter_by(consultation_id=consultation_id).all():
        purge(db, clip)
    db.delete(state)
    db.flush()
    for run in db.query(ProcessingRun).filter_by(consultation_id=consultation_id).all():
        db.query(ReviewVersion).filter_by(run_id=run.id).delete()
        db.query(GeneratedDraft).filter_by(run_id=run.id).delete()
        db.delete(run)
    db.query(Access).filter_by(consultation_id=consultation_id).delete()
    db.query(ReviewedNote).filter_by(consultation_id=consultation_id).delete()
    db.delete(db.get(Consultation, consultation_id))
    db.commit()
    if not erase_files():
        raise HTTPException(503, "Access removed. Local file erasure pending. Restart and verify storage.")
