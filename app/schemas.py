from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


SpeakerRole = Literal["doctor", "patient"]
SymptomStatus = Literal["reported", "denied", "unclear", "question"]


class ConsultationCreate(BaseModel):
    title: str = Field(default="Untitled consultation", max_length=200)


class ConsultationOut(BaseModel):
    id: str
    title: str
    created_at: datetime
    status: Literal["pending", "approved"] = "pending"
    model_config = {"from_attributes": True}


class AudioClipOut(BaseModel):
    id: str
    consultation_id: str
    speaker_role: SpeakerRole
    original_filename: str
    created_at: datetime
    model_config = {"from_attributes": True}


class SymptomEntry(BaseModel):
    english_name: str
    marathi_phrase: str
    status: SymptomStatus
    duration: str | None = None
    speaker_role: SpeakerRole
    source_audio_clip_id: str
    source_model: str
    evidence_id: str = ""
    evidence_start: int | None = Field(default=None, ge=0)
    evidence_end: int | None = Field(default=None, gt=0)
    decision: Literal["draft", "pending", "rejected"] = "draft"
    unresolved_reply: bool = False


class Disagreement(BaseModel):
    english_name: str
    kind: Literal["contradictory_status", "missing_symptom", "different_duration", "unclear"]
    whisper: SymptomEntry | None = None
    indic_conformer: SymptomEntry | None = None
    message: str


class ReviewUpdate(BaseModel):
    revision: int = Field(ge=0, strict=True)
    run_id: str
    resolved: list[str] = Field(default_factory=list)
    notes: list[SymptomEntry]
    approved: bool = False


class TranscriptOut(BaseModel):
    model: str
    transcript: str
    is_demo: bool
    clip_id: str | None = None
    speaker_role: SpeakerRole | None = None


class ProcessingOut(BaseModel):
    consultation_id: str
    transcripts: list[TranscriptOut]
    notes: list[SymptomEntry]
    evidence: list[SymptomEntry]
    disagreements: list[Disagreement]
