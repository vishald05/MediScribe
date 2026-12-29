from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


class Consultation(Base):
    __tablename__ = "consultations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    title: Mapped[str] = mapped_column(String(200), default="Untitled consultation")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class AudioClip(Base):
    __tablename__ = "audio_clips"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    consultation_id: Mapped[str] = mapped_column(ForeignKey("consultations.id"))
    speaker_role: Mapped[str] = mapped_column(String(20))
    original_filename: Mapped[str] = mapped_column(String(255))
    path: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class Inference(Base):
    __tablename__ = "inferences"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clip_id: Mapped[str] = mapped_column(ForeignKey("audio_clips.id"))
    model_name: Mapped[str] = mapped_column(String(40))
    transcript: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc))


class ReviewedNote(Base):
    __tablename__ = "reviewed_notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    consultation_id: Mapped[str] = mapped_column(ForeignKey("consultations.id"))
    payload: Mapped[str] = mapped_column(Text)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


def get_engine():
    url = get_settings().database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_engine(url, connect_args=connect_args)


engine = get_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, class_=Session)


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    username: Mapped[str] = mapped_column(unique=True)
    password_hash: Mapped[str]


class Login(Base):
    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    expires: Mapped[int]


class Access(Base):
    __tablename__ = "consultation_access"
    consultation_id: Mapped[str] = mapped_column(ForeignKey("consultations.id"), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    owner: Mapped[bool]


class PendingErase(Base):
    __tablename__ = "pending_erasure"
    filename: Mapped[str] = mapped_column(primary_key=True)


class Audit(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))
    actor: Mapped[str | None]
    target: Mapped[str | None]
    event: Mapped[str]
    status: Mapped[int]


class ProcessingRun(Base):
    __tablename__ = "processing_runs"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    consultation_id: Mapped[str] = mapped_column(ForeignKey("consultations.id"), index=True)
    revision: Mapped[int]
    transcripts: Mapped[list] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class GeneratedDraft(Base):
    __tablename__ = "generated_drafts"
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), primary_key=True)
    notes: Mapped[list] = mapped_column(JSON)
    evidence: Mapped[list] = mapped_column(JSON)
    flags: Mapped[list] = mapped_column(JSON)
    changed_clips: Mapped[list] = mapped_column(JSON)


class ReviewVersion(Base):
    __tablename__ = "review_versions"
    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    run_id: Mapped[str] = mapped_column(ForeignKey("processing_runs.id"), index=True)
    revision: Mapped[int]
    notes: Mapped[list] = mapped_column(JSON)
    resolved: Mapped[list] = mapped_column(JSON)
    approved: Mapped[bool]
    output: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc))


class Workspace(Base):
    __tablename__ = "workspaces"
    consultation_id: Mapped[str] = mapped_column(ForeignKey("consultations.id"), primary_key=True)
    revision: Mapped[int] = mapped_column(default=0)
    run_id: Mapped[str | None] = mapped_column(ForeignKey("processing_runs.id"))
    review_id: Mapped[str | None] = mapped_column(ForeignKey("review_versions.id"))
    needs_processing: Mapped[bool] = mapped_column(default=True)


def init_db() -> None:
    from .migration import upgrade
    upgrade(engine)
