import json
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import Depends, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from .config import get_settings
from .db import AudioClip, Consultation, Inference, ReviewedNote, SessionLocal, init_db
from .demo import transcript_for
from .models import ModelUnavailable, indic_model, whisper_model
from .nlp import compare_entries, extract_symptoms
from .schemas import AudioClipOut, ConsultationCreate, ConsultationOut, ProcessingOut, ReviewUpdate, SymptomEntry, TranscriptOut

@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="MediScribe-MR API", version="0.1.0", description="Marathi speech transcription and conservative clinical note extraction.", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origin_list, allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["*"])


def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Keep the app usable by ASGI test clients that do not enter the lifespan context.
init_db()


@app.get("/health")
def health():
    settings = get_settings()
    return {"status": "ok", "demo_mode": settings.demo_mode, "device": settings.resolved_device, "models": {"whisper": _available(whisper_model), "indic_conformer": _available(indic_model)}}


def _available(loader):
    if get_settings().demo_mode:
        return {"available": False, "reason": "demo_mode_enabled"}
    try:
        loader()
        return {"available": True}
    except Exception as exc:
        return {"available": False, "reason": str(exc)}


@app.post("/consultations", response_model=ConsultationOut)
def create_consultation(payload: ConsultationCreate, db: Session = Depends(db_session)):
    row = Consultation(title=payload.title)
    db.add(row); db.commit(); db.refresh(row)
    return row


@app.get("/consultations", response_model=list[ConsultationOut])
def list_consultations(db: Session = Depends(db_session)):
    rows = db.query(Consultation).order_by(Consultation.created_at.desc()).all()
    reviewed = {item.consultation_id: item.approved for item in db.query(ReviewedNote).all()}
    return [{"id": row.id, "title": row.title, "created_at": row.created_at, "status": "approved" if reviewed.get(row.id, False) else "pending"} for row in rows]


@app.post("/demo/consultation", response_model=ConsultationOut)
def create_demo_consultation(db: Session = Depends(db_session)):
    if not get_settings().demo_mode:
        raise HTTPException(409, "Demonstration mode is disabled")
    row = Consultation(title="Demo · Marathi symptom review")
    db.add(row); db.flush()
    db.add(AudioClip(consultation_id=row.id, speaker_role="patient", original_filename="fictional-marathi-fixture.webm", path="demo://fictional"))
    db.commit(); db.refresh(row)
    return row


@app.post("/consultations/{consultation_id}/clips", response_model=AudioClipOut)
async def upload_clip(consultation_id: str, speaker_role: str, audio: UploadFile = File(...), db: Session = Depends(db_session)):
    if speaker_role not in {"doctor", "patient"}:
        raise HTTPException(422, "speaker_role must be doctor or patient")
    consultation = db.get(Consultation, consultation_id)
    if not consultation:
        raise HTTPException(404, "Consultation not found")
    settings = get_settings()
    allowed = {".wav", ".mp3", ".webm", ".ogg", ".m4a", ".mp4", ".flac", ".aac"}
    suffix = Path(audio.filename or "audio.webm").suffix.lower() or ".webm"
    if suffix not in allowed:
        raise HTTPException(415, "Unsupported audio format")
    if audio.content_type and (not audio.content_type.startswith("audio/") and audio.content_type not in {"video/webm", "video/mp4", "application/octet-stream"}):
        raise HTTPException(415, "The uploaded file is not an audio media type")
    content = await audio.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, "Audio file is too large")
    clip_id = str(uuid4()); target = settings.storage_dir / f"{clip_id}{suffix}"
    target.write_bytes(content)
    row = AudioClip(id=clip_id, consultation_id=consultation_id, speaker_role=speaker_role, original_filename=audio.filename or target.name, path=str(target))
    db.add(row); db.commit(); db.refresh(row)
    return row


@app.get("/consultations/{consultation_id}/clips", response_model=list[AudioClipOut])
def list_clips(consultation_id: str, db: Session = Depends(db_session)):
    if not db.get(Consultation, consultation_id):
        raise HTTPException(404, "Consultation not found")
    return db.query(AudioClip).filter_by(consultation_id=consultation_id).order_by(AudioClip.created_at.asc()).all()


@app.get("/clips/{clip_id}/audio")
def stream_clip(clip_id: str, db: Session = Depends(db_session)):
    clip = db.get(AudioClip, clip_id)
    if not clip:
        raise HTTPException(404, "Audio clip not found")
    if clip.path.startswith("demo://") or not Path(clip.path).is_file():
        raise HTTPException(404, "Audio content is not available for this demonstration fixture")
    media_type = mimetypes.guess_type(clip.original_filename)[0] or "application/octet-stream"
    return FileResponse(clip.path, media_type=media_type, filename=clip.original_filename, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.delete("/clips/{clip_id}", status_code=204)
def delete_clip(clip_id: str, db: Session = Depends(db_session)):
    clip = db.get(AudioClip, clip_id)
    if not clip:
        raise HTTPException(404, "Audio clip not found")
    if not clip.path.startswith("demo://"):
        path = Path(clip.path)
        if path.is_file() and path.parent.resolve() == get_settings().storage_dir.resolve():
            path.unlink()
    db.delete(clip)
    db.commit()


@app.post("/consultations/{consultation_id}/process", response_model=ProcessingOut)
def process_consultation(consultation_id: str, db: Session = Depends(db_session)):
    clips = db.query(AudioClip).filter_by(consultation_id=consultation_id).all()
    if not clips:
        raise HTTPException(404, "No audio clips found")
    settings = get_settings(); all_w: list[SymptomEntry] = []; all_i: list[SymptomEntry] = []; outputs = []
    for clip in clips:
        for model_name, loader in (("whisper", whisper_model), ("indic_conformer", indic_model)):
            try:
                text = transcript_for(model_name) if settings.demo_mode else loader().transcribe(Path(clip.path))
                is_demo = settings.demo_mode
            except ModelUnavailable as exc:
                raise HTTPException(503, str(exc)) from exc
            db.add(Inference(clip_id=clip.id, model_name=model_name, transcript=text, is_demo=is_demo))
            outputs.append(TranscriptOut(model=model_name, transcript=text, is_demo=is_demo, clip_id=clip.id, speaker_role=clip.speaker_role))
            entries = extract_symptoms(text, clip.speaker_role, clip.id, model_name)
            (all_w if model_name == "whisper" else all_i).extend(entries)
    db.commit()
    return ProcessingOut(consultation_id=consultation_id, transcripts=outputs, notes=all_w, disagreements=compare_entries(all_w, all_i))


@app.get("/consultations/{consultation_id}/transcripts", response_model=list[TranscriptOut])
def transcripts(consultation_id: str, db: Session = Depends(db_session)):
    clips = {c.id for c in db.query(AudioClip).filter_by(consultation_id=consultation_id)}
    roles = {c.id: c.speaker_role for c in db.query(AudioClip).filter_by(consultation_id=consultation_id)}
    return [TranscriptOut(model=x.model_name, transcript=x.transcript, is_demo=x.is_demo, clip_id=x.clip_id, speaker_role=roles.get(x.clip_id)) for x in db.query(Inference).filter(Inference.clip_id.in_(clips)).all()]


@app.get("/consultations/{consultation_id}/notes")
def notes(consultation_id: str, db: Session = Depends(db_session)):
    inferences = db.query(Inference).join(AudioClip, Inference.clip_id == AudioClip.id).filter(AudioClip.consultation_id == consultation_id).all()
    by_model = {"whisper": [], "indic_conformer": []}
    roles = {c.id: c.speaker_role for c in db.query(AudioClip).filter_by(consultation_id=consultation_id)}
    for item in inferences:
        by_model[item.model_name].extend(extract_symptoms(item.transcript, roles[item.clip_id], item.clip_id, item.model_name))
    return {"notes": by_model["whisper"], "disagreements": compare_entries(by_model["whisper"], by_model["indic_conformer"])}


@app.put("/consultations/{consultation_id}/notes/review")
def review_notes(consultation_id: str, payload: ReviewUpdate, db: Session = Depends(db_session)):
    row = db.query(ReviewedNote).filter_by(consultation_id=consultation_id).first()
    if not row:
        row = ReviewedNote(consultation_id=consultation_id, payload="{}")
        db.add(row)
    row.payload = json.dumps([x.model_dump() for x in payload.notes], ensure_ascii=False); row.approved = payload.approved
    db.commit()
    return {"consultation_id": consultation_id, "approved": row.approved, "notes": payload.notes}
