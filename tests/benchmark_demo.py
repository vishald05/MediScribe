"""Small Windows demo benchmark. No ASR or recording files."""
import ctypes
import io
import os
from pathlib import Path
import secrets
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
import wave

import numpy as np


class Counters(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong),
                ("peak", ctypes.c_size_t), ("current", ctypes.c_size_t),
                ("remaining", ctypes.c_size_t * 6)]


def memory():
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(counters), counters.cb):
        raise ctypes.WinError()
    return counters.current / 2**20, counters.peak / 2**20


def tone(hz):
    output = io.BytesIO()
    with wave.open(output, "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        f.writeframes((3000*np.sin(2*np.pi*hz*np.arange(16000)/16000)).astype("<i2").tobytes())
    return output.getvalue()


def run():
    from fastapi.testclient import TestClient
    from app.accounts import create
    from app.main import app
    from app.db import SessionLocal, engine
    password = secrets.token_urlsafe(32)
    with SessionLocal.begin() as db:
        create(db, "fictional", password)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000),
                    headers={"X-MediScribe":"1"}) as client:
        assert client.post("/auth/login",json=dict(username="fictional",password=password)).is_success
        assert client.get("/health").json()["demo_mode"] is True
        cid = client.post("/consultations",json={}).json()["id"]
        base = "/consultations/"+cid
        uploads = []
        for revision, role in enumerate(("doctor", "patient")):
            audio = tone(440*(revision+1))
            start = perf_counter()
            result = client.post(base+"/clips?speaker_role="+role, headers={"X-Revision":str(revision)},
                                 files={"audio":(role+".wav",audio,"audio/wav")})
            uploads.append((perf_counter()-start)*1000)
            assert result.is_success
        initial, _ = memory()
        timings = []
        for revision in range(2, 7):
            start = perf_counter()
            response = client.post(base+"/process",headers={"X-Revision":str(revision)})
            timings.append((perf_counter()-start)*1000)
            data = response.json()
            assert response.is_success and len(data["transcripts"])==4
            assert all(t["is_demo"] for t in data["transcripts"])
        final, peak = memory()
        print("DEMO ONLY | two 1 s synthetic clips | TestClient | no model inference")
        print("Upload with decode (ms per clip):", [round(x,2) for x in uploads])
        print("Processing (ms per pair):", [round(x,2) for x in timings], "median", round(median(timings),2))
        print(f"Python working set MiB: before {initial:.2f}, after {final:.2f}, lifetime peak {peak:.2f}")
    engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ.update(MEDISCRIBE_DEMO_MODE="true", MEDISCRIBE_DEVICE="cpu",
                          MEDISCRIBE_DATABASE_URL="sqlite:///"+(root/"bench.db").as_posix(),
                          MEDISCRIBE_STORAGE_DIR=str(root/"clips"))
        run()
