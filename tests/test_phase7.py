"""Fictional sessions and media, with real SQLite, auth middleware and local decoding."""
import secrets
import pytest
from app import main
from app.accounts import create
from app.config import get_settings
from app.db import Audit, Login, SessionLocal
from app.security import cookie, digest
from conftest import local_client, signed_client
from test_real import wav


def header(data):
    return {"X-Revision": str(data["revision"])}


def upload(client, base, rev, audio, filename="fiction.wav"):
    return client.post(base+"/clips?speaker_role=patient", headers={"X-Revision":str(rev)},
                       files={"audio":(filename, audio, "audio/wav")})


@pytest.fixture
def record():
    with signed_client(main.app) as user:
        cid = user.post("/consultations", json={"title":"Fictional only"}).json()["id"]
        base = "/consultations/"+cid
        clip = upload(user, base, 0, wav()).json()["id"]
        data = user.post(base+"/process", headers={"X-Revision":"1"}).json()
        yield user, base, "/clips/"+clip, data


def review(data):
    return {"notes":data["notes"], "revision":data["revision"], "run_id":data["run_id"],
            "resolved":[f["flag_id"] for f in data["disagreements"]], "approved":True}


def test_anonymous_and_ownership(record):
    owner, base, clip, data = record
    with local_client(main.app) as anonymous, signed_client(main.app) as other:
        assert anonymous.get("/consultations").status_code == 401
        for path in ("/consultations","/demo/consultation"):
            assert anonymous.post(path,json={}).status_code == 401
        assert other.get("/consultations").json() == []
        for client, expected in ((anonymous,401),(other,404)):
            for path in (clip+"/audio",base+"/notes",base+"/clips",base+"/transcripts",base+"/history",
                         base+"/access",base+"/reviewers",base+"/export?revision=2"):
                assert client.get(path).status_code == expected
            assert client.post(base+"/process", headers=header(data)).status_code == expected
            assert client.delete(clip, headers=header(data)).status_code == expected
            assert client.delete(base, headers=header(data)).status_code == expected
            assert upload(client,base,2,wav()).status_code == expected
            assert client.put(base+"/notes/review",json=review(data)).status_code == expected
            assert client.put(base+"/reviewers",json=dict(username="who",enabled=True)).status_code==expected
        assert owner.get(base+"/notes").json()==data


def test_grant_is_scoped_and_revocable(record):
    owner, base, clip, data = record
    with signed_client(main.app) as reviewer:
        username = reviewer.get("/auth/me").json()["username"]
        second = owner.post("/demo/consultation").json()["id"]
        for enabled in (True,False):
            assert owner.put(base+"/reviewers",json=dict(username=username,enabled=enabled)).is_success
            if enabled:
                assert len(reviewer.get("/consultations").json())==1
                assert reviewer.get("/consultations/"+second+"/notes").status_code==404
                assert reviewer.get(clip+"/audio").content==wav()
                assert not reviewer.get(base+"/notes").json()["owner"]
                assert upload(reviewer,base,2,wav()).status_code==404
                assert reviewer.delete(clip, headers=header(data)).status_code==404
                assert reviewer.post(base+"/process",headers=header(data)).status_code==404
                assert reviewer.put(base+"/reviewers",json=dict(username=username,enabled=False)).status_code==404
                assert reviewer.put(base+"/notes/review",json=review(data)).json()["approved"]
                assert reviewer.get(base+"/export?revision=3").json()["approved_text"]
            else:
                assert reviewer.get(clip+"/audio").status_code==404
                assert reviewer.get(base+"/export?revision=3").status_code==404
                assert reviewer.put(base+"/notes/review",json=review(data)).status_code==404
                assert reviewer.get("/consultations").json()==[]


def test_login_revocation_expiry_origin_and_logs(caplog):
    username, secret = secrets.token_hex(6), secrets.token_urlsafe(24)
    with SessionLocal.begin() as db:
        create(db,username,secret)
    with local_client(main.app) as c:
        assert c.post("/auth/login",json=dict(username=username,password="incorrect")).status_code==401
        assert c.post("/auth/login",json=dict(username=username,password=secret),
                      headers={"origin":"https://untrusted.invalid"}).status_code==403
        for logout in (True,False):
            result = c.post("/auth/login",json=dict(username=username,password=secret))
            assert "httponly" in result.headers["set-cookie"].lower() and "samesite=strict" in result.headers["set-cookie"].lower()
            token=c.cookies.get(cookie())
            assert token not in result.text and secret not in result.text
            assert c.post("/consultations",json={},headers={"X-MediScribe":"0"}).status_code == 403
            assert c.get("/consultations",headers={"host":"untrusted.invalid"}).status_code == 400
            invalid = c.post("/consultations",json={"title":secret*20})
            assert invalid.status_code == 422 and secret not in invalid.text
            if logout:
                assert c.post("/auth/logout").is_success
                c.cookies.set(cookie(),token,domain="127.0.0.1",path="/")
            else:
                with SessionLocal.begin() as db:
                    db.get(Login,digest(token)).expires=0
            assert c.get("/consultations").status_code==401
            assert secret not in caplog.text and token not in caplog.text


def test_stream_bounds_decode_and_cleanup(record,monkeypatch):
    owner,base,clip,data=record
    settings=get_settings()
    monkeypatch.setattr(settings,"max_upload_mb",1)
    before=set(settings.storage_dir.iterdir())
    assert upload(owner,base,2,b"x"*1048577).status_code==413
    response=owner.post(base+"/clips?speaker_role=doctor",content=iter([b"x"*65536]*18),
        headers={"X-Revision":"2","Content-Type":"multipart/form-data; boundary=demo"})
    assert response.status_code in (400,413)
    boundary=b'--demo\r\nContent-Disposition: form-data; name="audio"; filename="test.wav"\r\nContent-Type: audio/wav\r\n\r\n'
    response=owner.post(base+"/clips?speaker_role=doctor",content=iter([boundary]+[b"x"*65536]*18+[b"\r\n--demo--\r\n"]),
        headers={"X-Revision":"2","Content-Type":"multipart/form-data; boundary=demo"})
    assert response.status_code==413
    assert upload(owner,base,2,b"wrong type").status_code==415
    assert upload(owner,base,2,b"RIFF0000WAVEbad").status_code==422
    assert upload(owner,base,2,wav(31)).status_code==422
    assert upload(owner,base,2,wav(),filename="fake.mp3").status_code==415
    assert owner.get(base+"/notes").json()==data
    assert set(settings.storage_dir.iterdir())==before


def test_erasure_includes_history_export_and_storage(record,caplog):
    owner,base,clip,data=record
    saved=owner.put(base+"/notes/review",json=review(data)).json()
    transcript=data["transcripts"][0]["transcript"]
    assert owner.get(base+"/export?revision=3").json()["approved_text"]
    current=owner.post(base+"/process",headers=header(saved)).json()
    path=get_settings().storage_dir/(clip.split("/")[-1]+".wav")
    assert path.exists()
    assert owner.delete(clip,headers=header(current)).status_code==204
    assert not path.exists()
    assert owner.get(clip+"/audio").status_code==404
    assert owner.get(base+"/export?revision=3").status_code==409
    for suffix in ("/notes","/history","/transcripts","/export?revision=5"):
        result=owner.get(base+suffix)
        assert result.status_code==200 and transcript not in result.text
        assert clip.split("/")[-1] not in result.text and saved["approved_text"] not in result.text
    new=upload(owner,base,5,wav()).json()["id"]
    assert owner.delete(base,headers={"X-Revision":"6"}).status_code==204
    assert not (get_settings().storage_dir/(new+".wav")).exists()
    assert owner.get(base+"/history").status_code==404
    with SessionLocal() as db:
        events=db.query(Audit).filter_by(target=data["consultation_id"]).all()
        assert {"delete_clip","delete_consultation","approve","export"} <= {event.event for event in events}
        assert transcript not in str([vars(e) for e in events])
    assert transcript not in caplog.text


def test_safe_failure(record,monkeypatch,caplog):
    owner,base,clip,data=record
    def fail(name):
        raise RuntimeError("PRIVATE_FICTIONAL_TEXT")
    monkeypatch.setattr(main,"transcript_for",fail)
    response=owner.post(base+"/process",headers=header(data))
    assert response.status_code==500
    assert "PRIVATE_FICTIONAL_TEXT" not in response.text+caplog.text
    assert owner.get(base+"/notes").json()==data



def test_unassigned_records_need_explicit_operator_assignment():
    from app.accounts import assign
    from app.db import Consultation, Workspace
    username, password = secrets.token_hex(6), secrets.token_urlsafe(24)
    with SessionLocal.begin() as db:
        create(db,username,password)
        row=Consultation(title="Unassigned fictional record")
        db.add(row)
        db.flush()
        cid=row.id
        db.add(Workspace(consultation_id=cid))
    with local_client(main.app) as client:
        assert client.post("/auth/login",json=dict(username=username,password=password)).is_success
        base="/consultations/"+cid
        assert client.get(base+"/notes").status_code==404
        assert client.get("/consultations").json()==[]
        with SessionLocal.begin() as db:
            assert assign(db,username)==1
        assert client.get(base+"/notes").json()["owner"]
        with signed_client(main.app) as other:
            assert other.get(base+"/notes").status_code==404


def test_locked_file_retries_without_restoring_access(record,monkeypatch):
    from pathlib import Path
    from app.db import PendingErase
    from app.storage import erase_files
    owner,base,clip,data=record
    target=get_settings().storage_dir/(clip.split("/")[-1]+".wav")
    unlink=Path.unlink
    def locked(path,*args,**kwargs):
        if path==target:
            raise PermissionError("simulated file lock")
        return unlink(path,*args,**kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path,"unlink",locked)
        result=owner.delete(clip,headers=header(data))
        assert result.status_code==503 and "pending" in result.text
        assert "simulated" not in result.text
        assert owner.get(clip+"/audio").status_code==404
        assert owner.get(base+"/transcripts").json()==[]
        assert target.exists()
        with SessionLocal() as db:
            assert db.get(PendingErase,target.name)
    assert erase_files() and not target.exists()
    with SessionLocal() as db:
        assert not db.get(PendingErase,target.name)
