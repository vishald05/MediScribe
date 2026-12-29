"""Local intake, bounded media validation, and source-scoped erasure."""
import json
from pathlib import Path
import re
from threading import BoundedSemaphore

from fastapi import HTTPException
from starlette.datastructures import UploadFile

from .audio import AudioError, decode
from .config import get_settings
from .db import (GeneratedDraft, Inference, PendingErase, ProcessingRun,
                 ReviewedNote, ReviewVersion, SessionLocal)
from .security import upload_limit

FORMATS = {".wav":"wav", ".flac":"flac", ".ogg":"ogg", ".webm":"matroska",
           ".m4a":"mov", ".mp4":"mov", ".aac":"aac", ".mp3":"mp3"}
slots = BoundedSemaphore(2)


def source_path(clip):
    path = Path(clip.path)
    if (path.parent.resolve() != get_settings().storage_dir.resolve() or path.is_symlink()
            or path.stem != clip.id or path.suffix not in FORMATS):
        raise HTTPException(404, "Audio unavailable.")
    return path


async def receive_file(request, clip_id):
    async with request.form(max_files=1, max_fields=0, max_part_size=65536) as form:
        audio = form.get("audio")
        if not isinstance(audio, UploadFile):
            raise HTTPException(422, "One audio file is required.")
        filename = Path(audio.filename or "").name
        suffix = Path(filename).suffix.lower()
        mime = (audio.content_type or "").split(";")[0]
        if (suffix not in FORMATS or len(filename)>180 or not filename.isprintable()
                or not (mime.startswith("audio/") or mime in {"video/webm","video/mp4","application/octet-stream"})):
            raise HTTPException(415, "Unsupported audio format.")
        target = get_settings().storage_dir / (clip_id + suffix)
        size = 0
        try:
            with target.open("xb") as dest:
                while chunk := await audio.read(65536):
                    size += len(chunk)
                    if size > upload_limit():
                        raise HTTPException(413, "Recording exceeds the upload limit.")
                    dest.write(chunk)
            return target, filename
        except BaseException:
            target.unlink(missing_ok=True)
            raise


def validate_media(path):
    with path.open("rb") as f:
        prefix = f.read(12)
    kind = FORMATS[path.suffix]
    valid = {
        "wav": prefix.startswith((b"RIFF", b"RF64")) and prefix[8:] == b"WAVE",
        "matroska": prefix.startswith(b"\x1aE\xdf\xa3"),
        "flac": prefix.startswith(b"fLaC"),
        "ogg": prefix.startswith(b"OggS"),
        "mov": prefix[4:8] == b"ftyp",
        "aac": prefix.startswith((b"\xff\xf1", b"\xff\xf9")),
        "mp3": prefix.startswith(b"ID3") or (len(prefix)>1 and prefix[0]==255 and prefix[1]&224==224),
    }
    if not valid[kind]:
        raise HTTPException(415, "The file does not match its media type.")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "Audio validation busy. Retry shortly.")
    try:
        decode(path, container=kind)
    except AudioError:
        raise HTTPException(422, "Invalid, silent or undecodable audio. Use at most 30 seconds.") from None
    finally:
        slots.release()


def purge(db, clip):
    cid = clip.id
    if not clip.path.startswith("demo://"):
        db.add(PendingErase(filename=source_path(clip).name))
    db.query(Inference).filter_by(clip_id=cid).delete()
    for old in db.query(ReviewedNote).filter_by(consultation_id=clip.consultation_id):
        remaining = [n for n in json.loads(old.payload) if n.get("source_audio_clip_id") not in (None, cid)]
        old.payload, old.approved = json.dumps(remaining), False
    for run in db.query(ProcessingRun).filter_by(consultation_id=clip.consultation_id):
        if not any(t["clip_id"] == cid for t in run.transcripts):
            continue
        run.transcripts = [t for t in run.transcripts if t["clip_id"] != cid]
        draft = db.get(GeneratedDraft, run.id)
        draft.notes = [n for n in draft.notes if n["source_audio_clip_id"] != cid]
        draft.evidence = [n for n in draft.evidence if n["source_audio_clip_id"] != cid]
        draft.flags = [f for f in draft.flags if (f["whisper"] or f["indic_conformer"])["source_audio_clip_id"] != cid]
        draft.changed_clips = [c for c in draft.changed_clips if c != cid]
        for review in db.query(ReviewVersion).filter_by(run_id=run.id):
            review.notes = [n for n in review.notes if n["source_audio_clip_id"] != cid]
            review.approved, review.output, review.resolved = False, None, []
    db.delete(clip)


def erase_files():
    complete = True
    with SessionLocal.begin() as db:
        for item in db.query(PendingErase):
            path = get_settings().storage_dir / item.filename
            if not re.fullmatch(r"[0-9a-f-]{36}\.[a-z0-9]+",item.filename) or path.suffix not in FORMATS:
                complete = False
                continue
            try:
                path.unlink(missing_ok=True)
                db.delete(item)
            except OSError:
                complete = False
    return complete
