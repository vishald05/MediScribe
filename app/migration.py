"""Offline SQLite migration. Downgrade writes a separate legacy database without touching history."""
import argparse
import json
from pathlib import Path
import sqlite3
from uuid import uuid4

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from .db import AudioClip, Base, Consultation, Inference, ReviewedNote, Workspace
from .nlp import merge_review
from .schemas import SymptomEntry
from .versions import publish, save_version, snapshot

LEGACY = [m.__table__ for m in (Consultation, AudioClip, Inference, ReviewedNote)]


def backup(path, dest):
    dest.parent.mkdir(exist_ok=True, parents=True)
    dest.touch(exist_ok=False)
    with sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True) as src, sqlite3.connect(dest) as dst:
        src.backup(dst)
        if dst.execute("pragma integrity_check").fetchone() != ("ok",):
            raise RuntimeError("SQLite backup verification failed")


def import_legacy(db):
    for consultation in db.query(Consultation):
        cid = consultation.id
        state = Workspace(consultation_id=cid, revision=0)
        db.add(state)
        roles = {c.id: c.speaker_role for c in db.query(AudioClip).filter_by(consultation_id=cid)}
        latest = {}
        for row in db.query(Inference).filter(Inference.clip_id.in_(roles)).order_by(Inference.id):
            latest[row.clip_id, row.model_name] = dict(clip_id=row.clip_id, model=row.model_name,
                speaker_role=roles[row.clip_id], transcript=row.transcript, is_demo=row.is_demo)
        if not latest:
            continue
        publish(db, state, list(latest.values()))
        state.needs_processing = any((clip, model) not in latest for clip in roles
                                     for model in ("whisper", "indic_conformer"))
        originals = [SymptomEntry(**n) for n in snapshot(db, state)["notes"]]
        for row in db.query(ReviewedNote).filter_by(consultation_id=cid).order_by(ReviewedNote.id):
            # Original payload and historical approval remain untouched in reviewed_notes.
            saved = json.loads(row.payload)
            linked = [n for n in saved if n.get("evidence_id")]
            save_version(db, state, merge_review(originals, linked, roles), [], False, "legacy")


def upgrade(engine):
    tables = set(inspect(engine).get_table_names())
    if set(Base.metadata.tables) <= tables:
        return
    if "workspaces" in tables and not {"generated_drafts","processing_runs","review_versions"} <= tables:
        raise RuntimeError("Incomplete migration. Check the backup before starting.")
    if tables and engine.url.database not in (None, ":memory:"):
        path = Path(engine.url.database)
        backup(path, path.parent / "phase7-backups" / (path.stem + "-" + uuid4().hex + ".db"))
    with engine.connect() as conn:
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        legacy = not inspect(conn).has_table("workspaces")
        Base.metadata.create_all(conn)
        if legacy:
            with Session(conn) as db:
                import_legacy(db)
                db.flush()
        conn.commit()


def downgrade(engine, out):
    # Export the active projection only. Keep the original versioned file for full history.
    out.touch(exist_ok=False)
    target = create_engine("sqlite:///" + out.resolve().as_posix())
    try:
        Base.metadata.create_all(target, tables=LEGACY)
        with Session(engine) as src, Session(target) as dst, dst.begin():
            src.connection().exec_driver_sql("BEGIN")
            for model in (Consultation, AudioClip):
                for obj in src.query(model):
                    dst.add(model(**{c.name: getattr(obj, c.name) for c in model.__table__.columns}))
            for head in src.query(Workspace):
                data = snapshot(src, head)
                for row in data["transcripts"]:
                    dst.add(Inference(clip_id=row["clip_id"], model_name=row["model"],
                                      transcript=row["transcript"], is_demo=row["is_demo"]))
                if head.review_id:
                    dst.add(ReviewedNote(consultation_id=head.consultation_id,
                                         payload=json.dumps(data["notes"]), approved=False))
    finally:
        target.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--downgrade-to", type=Path)
    args = parser.parse_args()
    if not args.database.is_file():
        parser.error("Expected an existing database")
    engine = create_engine("sqlite:///" + args.database.resolve().as_posix())
    if args.downgrade_to:
        downgrade(engine, args.downgrade_to)
    else:
        upgrade(engine)
