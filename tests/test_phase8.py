"""End-to-end local API regressions. Demo text is scripted, model failures are injected."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from app import main, models
from app.config import get_settings
from conftest import signed_client
from test_real import wav


def test_distinct_sources_review_and_export():
    with signed_client(main.app) as client:
        cid = client.post("/consultations", json={"title":"Fictional source alignment"}).json()["id"]
        base = "/consultations/" + cid
        clips = {}
        for revision, role in enumerate(("doctor","patient")):
            audio = wav(hz=440 if role=="doctor" else 880)
            # Misleading filenames must never override the explicitly selected speaker.
            filename = "patient.wav" if role=="doctor" else "doctor.wav"
            response = client.post(base+"/clips?speaker_role="+role, headers={"X-Revision":str(revision)},
                                   files={"audio":(filename,audio,"audio/wav")})
            assert response.status_code == 200
            clip = response.json()
            assert clip["speaker_role"] == role
            clips[role] = clip["id"]
            assert client.get("/clips/"+clip["id"]+"/audio").content == audio
        data = client.post(base+"/process", headers={"X-Revision":"2"}).json()
        assert len(data["transcripts"]) == 4
        assert {t["model"] for t in data["transcripts"]} == {"whisper","indic_conformer"}
        assert all(t["is_demo"] and t["clip_id"] == clips[t["speaker_role"]] for t in data["transcripts"])
        assert len(data["disagreements"]) == 2
        for flag in data["disagreements"]:
            a, b = flag["whisper"], flag["indic_conformer"]
            assert a["speaker_role"] == b["speaker_role"]
            assert a["source_audio_clip_id"] == b["source_audio_clip_id"] == clips[a["speaker_role"]]
            assert flag["kind"] == "contradictory_status"
        notes = data["notes"]
        review = dict(notes=notes, revision=3, run_id=data["run_id"], approved=False,
                      resolved=[f["flag_id"] for f in data["disagreements"]])
        doctor = next(n for n in notes if n["speaker_role"] == "doctor")
        for change in (dict(speaker_role="patient"), dict(source_audio_clip_id=clips["patient"])):
            wrong = [dict(n, **change) if n is doctor else n for n in notes]
            assert client.put(base+"/notes/review",json=dict(review,notes=wrong)).status_code == 422
        fever = next(n for n in notes if n["speaker_role"]=="patient" and n["english_name"]=="fever")
        fever["status"] = "denied"
        assert client.put(base+"/notes/review",json=review).status_code == 200
        assert client.get(base+"/notes").json()["notes"] == notes
        approved = client.put(base+"/notes/review",json=dict(review,revision=4,approved=True)).json()
        reopened = client.get(base+"/notes").json()
        assert approved == reopened and approved["approved"]
        text = client.get(base+"/export?revision=5").json()["approved_text"]
        assert text == reopened["approved_text"] and "patient: fever (denied)" in text and "doctor" not in text
        assert client.delete("/clips/"+clips["patient"],headers={"X-Revision":"5"}).status_code == 204
        assert client.get("/clips/"+clips["patient"]+"/audio").status_code == 404
        assert client.get("/clips/"+clips["doctor"]+"/audio").content == wav(hz=440)
        after = client.get(base+"/notes").json()
        assert not after["approved"] and len(after["transcripts"]) == 2
        assert all(t["speaker_role"]=="doctor" for t in after["transcripts"])


def test_simultaneous_processing_commits_only_once(monkeypatch):
    gate = Barrier(2, timeout=10)
    script = main.transcript_for
    def synchronized(name):
        if name == "whisper":
            gate.wait()
        return script(name)
    monkeypatch.setattr(main,"transcript_for",synchronized)
    with signed_client(main.app) as client, ThreadPoolExecutor(2) as pool:
        base = "/consultations/"+client.post("/demo/consultation").json()["id"]
        replies = [pool.submit(client.post, base+"/process", headers={"X-Revision":"0"}) for _ in range(2)]
        assert sorted(r.result().status_code for r in replies)==[200,409]
        assert len(client.get(base+"/history").json())==1
        assert len(client.get(base+"/transcripts").json())==2


@pytest.mark.parametrize("broken", ["whisper","indic_conformer"])
def test_real_loader_failure_never_calls_fixture(monkeypatch, broken):
    settings = get_settings()
    monkeypatch.setattr(settings,"demo_mode",False)
    monkeypatch.setattr(settings,"device","cpu")
    monkeypatch.setattr(models,"_loaded",{})
    calls = []

    class Adapter:
        def transcribe(self, audio):
            return "मला ताप आहे"

    def fail():
        calls.append(broken)
        raise OSError("private loader diagnostic")

    def forbidden(name):
        calls.append("demo")
        raise AssertionError("Unexpected scripted transcript")

    monkeypatch.setattr(main,"transcript_for",forbidden)
    monkeypatch.setattr(models,"WhisperAdapter",fail if broken=="whisper" else Adapter)
    monkeypatch.setattr(models,"IndicConformerAdapter",fail if broken=="indic_conformer" else Adapter)
    with signed_client(main.app) as client:
        assert client.get("/health").json()["demo_mode"] is False
        assert client.post("/demo/consultation").status_code==409
        base = "/consultations/"+client.post("/consultations",json={}).json()["id"]
        assert client.post(base+"/clips?speaker_role=patient",headers={"X-Revision":"0"},
                           files={"audio":("tone.wav",wav(),"audio/wav")}).status_code==200
        before = client.get(base+"/notes").json()
        result = client.post(base+"/process",headers={"X-Revision":"1"})
        assert calls==[broken] and result.status_code==503
        assert "private loader diagnostic" not in result.text
        assert client.get(base+"/notes").json()==before
        assert client.get(base+"/history").json()==[]
        assert client.get(base+"/transcripts").json()==[]
