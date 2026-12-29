"""Immutable snapshots. Callers serialize head changes with a short SQLite write transaction."""
from hashlib import sha256

from .db import AudioClip, GeneratedDraft, ProcessingRun, ReviewVersion, Workspace
from .nlp import SYMPTOMS, compare_entries, merge_review, review_draft, review_entries, validate_review
from .schemas import AudioClipOut, SymptomEntry


def render(notes):
    return "; ".join(f"patient: {n.english_name} ({n.status}" +
                     (f", {n.duration}" if n.duration else "") + ")"
                     for n in notes if n.decision == "draft" and n.speaker_role == "patient"
                     and not n.unresolved_reply and n.status != "question")


def approval(db, state):
    return bool(state.review_id and not state.needs_processing and db.get(ReviewVersion, state.review_id).approved)


def save_version(db, state, notes, resolved, approved, origin):
    version = ReviewVersion(run_id=state.run_id, revision=state.revision, notes=[n.model_dump() for n in notes],
                            resolved=resolved, approved=approved, origin=origin,
                            output=render(notes) + "." if approved else None)
    db.add(version)
    db.flush()
    state.review_id = version.id


def by_clip(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row["clip_id"], {})[row["model"]] = row
    return groups


def publish(db, state, transcripts):
    old = db.get(ProcessingRun, state.run_id) if state.run_id else None
    saved = db.get(ReviewVersion, state.review_id) if state.review_id else None
    previous = by_clip(old.transcripts) if old else {}
    incoming = by_clip(transcripts)
    changed = {cid for cid in incoming if cid in previous and previous[cid] != incoming[cid]}
    run = ProcessingRun(consultation_id=state.consultation_id, revision=state.revision, transcripts=transcripts)
    db.add(run)
    db.flush()
    sides = {"whisper": [], "indic_conformer": []}
    for t in transcripts:
        sides[t["model"]].extend(review_entries(t["transcript"], t["speaker_role"], t["clip_id"], t["model"]))
    w, i = sides.values()
    flags = compare_entries(w, i)
    draft = review_draft(w, flags)
    checks = []
    for flag in flags:
        ids = [e.evidence_id if e else "" for e in (flag.whisper, flag.indic_conformer)]
        key = sha256("|".join([flag.kind, *ids]).encode()).hexdigest()
        checks.append(dict(flag.model_dump(), flag_id=key))
    if old:
        # Extraction rules may change without changing a transcript.
        previous_draft = db.get(GeneratedDraft, old.id)
        prior = previous_draft.evidence
        for cid in previous_draft.changed_clips:
            if cid in incoming and (not saved or "changed-" + cid not in saved.resolved):
                changed.add(cid)
        for cid in incoming.keys() & previous.keys():
            if ([e for e in prior if e["source_audio_clip_id"] == cid] !=
                    [e.model_dump() for e in w+i if e.source_audio_clip_id == cid]):
                changed.add(cid)
    db.add(GeneratedDraft(run_id=run.id, notes=[n.model_dump() for n in draft],
                          evidence=[e.model_dump() for e in w+i], flags=checks, changed_clips=sorted(changed)))
    state.run_id, state.review_id, state.needs_processing = run.id, None, False
    if saved:
        roles = {t["clip_id"]: t["speaker_role"] for t in transcripts}
        safe = [n for n in saved.notes if n["source_audio_clip_id"] not in changed]
        current = merge_review(draft, safe, roles)
        save_version(db, state, current, [], False, "carried")
    db.flush()


def visible(rows, roles):
    return [r for r in rows if r["source_audio_clip_id"] in roles]


def snapshot(db, state):
    clips = db.query(AudioClip).filter_by(consultation_id=state.consultation_id).order_by(AudioClip.created_at).all()
    roles = {c.id: c.speaker_role for c in clips}
    run = db.get(ProcessingRun, state.run_id) if state.run_id else None
    draft = db.get(GeneratedDraft, state.run_id) if run else None
    review = db.get(ReviewVersion, state.review_id) if state.review_id else None
    approved = approval(db, state)
    rows = [r for r in run.transcripts if r["clip_id"] in roles] if run else []
    flags = [f for f in draft.flags if (f["whisper"] or f["indic_conformer"])["source_audio_clip_id"] in roles] if draft else []
    changed = [cid for cid in draft.changed_clips if cid in roles] if draft else []
    return dict(consultation_id=state.consultation_id, revision=state.revision, run_id=state.run_id,
                review_id=state.review_id, approved=approved, approved_text=review.output if approved else None,
                needs_processing=state.needs_processing, transcripts=rows,
                clips=[AudioClipOut.model_validate(c) for c in clips],
                notes=visible(review.notes if review else draft.notes, roles) if draft else [],
                evidence=visible(draft.evidence, roles) if draft else [], disagreements=flags,
                resolved=review.resolved if review and not state.needs_processing else [],
                changed_clips=changed, symptom_names=[s.english for s in SYMPTOMS])


def review(db, state, payload):
    draft = db.get(GeneratedDraft, state.run_id)
    run = db.get(ProcessingRun, state.run_id)
    roles = {t["clip_id"]: t["speaker_role"] for t in run.transcripts}
    validate_review(payload.notes, [SymptomEntry(**n) for n in draft.notes], roles, payload.approved)
    required = {f["flag_id"] for f in draft.flags} | {"changed-" + cid for cid in draft.changed_clips}
    checked = set(payload.resolved)
    if not checked <= required or len(checked) != len(payload.resolved):
        raise ValueError("Unknown or repeated review decision.")
    if payload.approved and checked != required:
        raise ValueError("Review each disagreement and changed clip before approval.")
    if payload.approved and not render(payload.notes):
        raise ValueError("Approval requires at least one included patient finding.")
    state.revision += 1
    save_version(db, state, payload.notes, payload.resolved, payload.approved, "reviewer")
