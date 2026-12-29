import io
import wave

from conftest import signed_client
from app.main import app


def test_review_roundtrip_and_reprocessing():
    with signed_client(app) as client:
        cid = client.post("/demo/consultation").json()["id"]
        base = f"/consultations/{cid}"
        result = client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])}).json()
        assert len(result["transcripts"]) == 2
        assert all(t["is_demo"] for t in result["transcripts"])
        assert any(d["kind"] == "contradictory_status" for d in result["disagreements"])
        notes = result["notes"]
        fever = next(n for n in notes if n["english_name"] == "fever")
        assert fever["status"] == "reported"
        fever["status"] = "denied"
        for approved in (False, True):
            current = client.get(base + "/notes").json()
            response = client.put(base + "/notes/review", json={"notes": notes, "approved": approved,
                "run_id": current["run_id"], "revision": current["revision"],
                "resolved": [f["flag_id"] for f in current["disagreements"]]})
            assert response.status_code == 200
            reopened = client.get(base + "/notes").json()
            assert reopened["notes"] == notes
            assert reopened["approved"] == approved
        assert client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])}).status_code == 200
        assert len(client.get(base + "/transcripts").json()) == 2
        reopened = client.get(base + "/notes").json()
        assert not reopened["approved"]
        assert reopened["notes"] == notes


def test_wav_upload_stream_and_delete():
    buff = io.BytesIO()
    with wave.open(buff, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        wav.writeframes(b"\x00\x12\x00\xee"*800)
    with signed_client(app) as client:
        cid = client.post("/consultations", json={"title": "Test only"}).json()["id"]
        base = f"/consultations/{cid}"
        for role in ("doctor", "patient"):
            response = client.post(base + "/clips?speaker_role=" + role, headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])},
                                   files={"audio": ("sample.wav", buff.getvalue(), "audio/wav")})
            clip = response.json()["id"]
            assert client.get(f"/clips/{clip}/audio").content == buff.getvalue()
        result = client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])}).json()
        assert len(result["transcripts"]) == 4
        assert len(result["disagreements"]) == 2
        assert client.delete(f"/clips/{clip}", headers={"X-Revision": str(result["revision"])}).status_code == 204
        assert client.get(f"/clips/{clip}/audio").status_code == 404
        assert len(client.get(base + "/transcripts").json()) == 2
        assert all(n["source_audio_clip_id"] != clip for n in client.get(base + "/notes").json()["notes"])
