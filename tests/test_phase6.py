"""Offline revision and history checks, using fictional scripts and isolated SQLite."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import json

from conftest import signed_client
import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app import main
from app.db import Base, AudioClip, Consultation, Inference, ReviewedNote, Workspace
from test_real import wav
from app.migration import LEGACY, downgrade, upgrade
from app.nlp import review_entries
from app.versions import snapshot


@pytest.fixture
def workspace():
    with signed_client(main.app) as client:
        cid = client.post("/demo/consultation").json()["id"]
        base = "/consultations/" + cid
        first = client.post(base+"/process", headers={"X-Revision":"0"}).json()
        yield client, base, first


def headers(state):
    return {"X-Revision": str(state["revision"])}


def payload(state, approve=True):
    return dict(notes=state["notes"], revision=state["revision"], run_id=state["run_id"],
                approved=approve, resolved=[f["flag_id"] for f in state["disagreements"]])


def test_stale_empty_and_history(workspace):
    c, base, first = workspace
    url = base+"/notes/review"
    data = payload(first)
    for changes in ({"resolved":[]}, {"resolved":["fake"]}, {"notes":[]},
                    {"notes":[dict(n, decision="rejected") for n in first["notes"]]}):
        assert c.put(url, json=dict(data, **changes)).status_code == 422
    assert c.put(url, json=dict(data, run_id="older")).status_code == 409
    assert c.put(url, json={"notes":first["notes"]}).status_code == 422
    approved = c.put(url, json=data).json()
    assert approved["approved"] and approved["approved_text"]
    assert c.put(url, json=data).status_code == 409
    assert c.post(base+"/process", headers=headers(first)).status_code == 409
    assert c.delete("/clips/"+first["clips"][0]["id"], headers=headers(first)).status_code == 409
    edited = payload(approved, False)
    edited["notes"][0]["duration"] = "2 days"
    updated = c.put(url, json=edited).json()
    assert not updated["approved"] and updated["approved_text"] is None
    assert c.get(base+"/notes").json() == updated
    history = c.get(base+"/history").json()
    assert len(history) == 1 and len(history[0]["reviews"]) == 2
    assert history[0]["reviews"][0]["output"] == approved["approved_text"]
    assert history[0]["draft"]["notes"] == first["notes"]


def test_changed_other_model_and_repeated_run(workspace, monkeypatch):
    c, base, first = workspace
    data = payload(first)
    data["notes"][0]["status"] = "denied"
    approved = c.put(base+"/notes/review", json=data).json()
    original = main.transcript_for
    monkeypatch.setattr(main, "transcript_for", lambda name: original(name) + ("!" if name=="indic_conformer" else ""))
    changed = c.post(base+"/process", headers=headers(approved)).json()
    assert not changed["approved"] and changed["resolved"] == []
    assert changed["notes"][0]["status"] == "reported"
    assert changed["notes"][0]["evidence_id"] == first["notes"][0]["evidence_id"]
    assert changed["changed_clips"] == [first["clips"][0]["id"]]
    again = c.post(base+"/process", headers=headers(changed)).json()
    assert len(c.get(base+"/transcripts").json()) == 2
    assert len(c.get(base+"/history").json()) == 3
    assert again["changed_clips"] == changed["changed_clips"]
    check = payload(again)
    assert c.put(base+"/notes/review", json=check).status_code == 422
    check["resolved"].append("changed-"+changed["changed_clips"][0])
    assert c.put(base+"/notes/review", json=check).json()["approved"]


def test_processing_race(workspace, monkeypatch):
    c, base, first = workspace
    started, resume = Event(), Event()
    original = main.transcript_for

    def paused(name):
        started.set()
        assert resume.wait(10)
        return original(name)

    monkeypatch.setattr(main, "transcript_for", paused)
    with ThreadPoolExecutor(1) as pool:
        running = pool.submit(c.post, base+"/process", headers=headers(first))
        assert started.wait(10)
        try:
            saved = c.put(base+"/notes/review", json=payload(first)).json()
        finally:
            resume.set()
        assert running.result().status_code == 409
    assert c.get(base+"/notes").json() == saved
    assert len(c.get(base+"/history").json()) == 1


def test_upload_blocks_old_approval(workspace):
    c, base, first = workspace
    saved = c.put(base+"/notes/review", json=payload(first)).json()
    files = {"audio":("fiction.wav", wav(), "audio/wav")}
    path = base+"/clips?speaker_role=patient"
    assert c.post(path, files=files, headers=headers(saved)).is_success
    assert c.post(path, files=files, headers=headers(saved)).status_code == 409
    pending = c.get(base+"/notes").json()
    assert pending["needs_processing"] and not pending["approved"] and len(pending["clips"]) == 2
    assert c.put(base+"/notes/review", json=payload(pending)).status_code == 409
    current = c.post(base+"/process", headers=headers(pending)).json()
    assert len(current["transcripts"]) == 4 and len(current["disagreements"]) == 2
    incomplete = payload(current)
    incomplete["resolved"].pop()
    assert c.put(base+"/notes/review", json=incomplete).status_code == 422


def test_upgrade_and_legacy_export(tmp_path):
    engine = create_engine("sqlite:///"+(tmp_path/"legacy.db").as_posix())
    Base.metadata.create_all(engine, tables=LEGACY)
    with Session(engine) as db, db.begin():
        db.add(Consultation(id="c",title="Fictional"))
        db.add(AudioClip(id="a",consultation_id="c",speaker_role="patient",original_filename="a.wav",path="demo://a"))
        for name in ("whisper","indic_conformer"):
            db.add(Inference(clip_id="a",model_name=name,transcript="ताप आहे",is_demo=True))
        entry = review_entries("ताप आहे","patient","a","whisper")[0]
        entry.status = "denied"
        db.add(ReviewedNote(consultation_id="c",payload=json.dumps([entry.model_dump()]),approved=True))
    upgrade(engine)
    upgrade(engine)
    backups = list((tmp_path/"phase7-backups").glob("*.db"))
    assert len(backups)==1
    assert len(inspect(create_engine("sqlite:///"+backups[0].as_posix())).get_table_names())==4
    with Session(engine) as db:
        current = snapshot(db,db.get(Workspace,"c"))
        assert current["notes"][0]["status"]=="denied" and not current["approved"]
        assert db.query(ReviewedNote).one().approved
    out = tmp_path/"export.db"
    downgrade(engine,out)
    with pytest.raises(FileExistsError):
        downgrade(engine,out)
    with Session(create_engine("sqlite:///"+out.as_posix())) as db:
        assert db.query(Inference).count()==2
        assert json.loads(db.query(ReviewedNote).one().payload)==current["notes"]
    with Session(engine, expire_on_commit=False) as db:
        from app.accounts import assign, create
        user = create(db, "legacy", "fictional fixture only")
        assign(db, user.username)
        db.info.update(actor=user.id, scope={})
        db.commit()
        main.delete_clip("a", current["revision"], db)
        assert db.connection().exec_driver_sql("PRAGMA foreign_key_check").all() == []
        assert db.query(main.ProcessingRun).one().transcripts == []
