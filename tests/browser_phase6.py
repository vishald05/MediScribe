"""Loopback-only Edge integration checks. Run from the project root after building."""
from contextlib import contextmanager
import os
import secrets
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import urlopen

DEMO = """from app import main
import uvicorn
{setup}
uvicorn.run(main.app, host='127.0.0.1', port=8000, log_level='error')
"""
FAILURE = """def scripted(name):
    if name == 'indic_conformer':
        raise main.ModelUnavailable('Simulated second-model failure')
    return 'fictional'
main.transcript_for = scripted"""
SPECIAL = """main.transcript_for = lambda name: 'नाही' if name == 'whisper' else 'खोकला आहे'"""
LOAD_ERROR = """from app import models
def unavailable():
    raise OSError('Injected loader failure')
def no_demo(name):
    raise AssertionError('Unexpected demo fallback')
models.WhisperAdapter = unavailable
main.transcript_for = no_demo"""


@contextmanager
def server(command, url):
    with subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
        try:
            for _ in range(120):
                if child.poll() is not None:
                    raise RuntimeError("Server exited")
                try:
                    with urlopen(url, timeout=1):
                        break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError(url)
            yield
        finally:
            child.terminate()
            child.wait()


def check(setup, *tests):
    with server([sys.executable, "-B", "-X", "utf8", "-c", DEMO.format(setup=setup)],
                "http://127.0.0.1:8000/health"):
        for test in tests:
            subprocess.run(["node", *test.split()], check=True, timeout=120)


if __name__ == "__main__":
    for port in (5173, 8000):
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", port))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        os.environ.update(MEDISCRIBE_DEMO_MODE="true", MEDISCRIBE_DEVICE="cpu",
                          MEDISCRIBE_DATABASE_URL="sqlite:///" + (root/"test.db").as_posix(),
                          MEDISCRIBE_STORAGE_DIR=str(root/"audio"), PHASE6_SNAPSHOT=str(root/"approved.json"))
        os.environ["MR_TEST_PASSPHRASE"] = secrets.token_urlsafe(32)
        subprocess.run([sys.executable, "-B", "-c", """import os
from app.db import init_db, SessionLocal
from app.accounts import create
init_db()
with SessionLocal.begin() as db:
    create(db, 'fictional', os.environ['MR_TEST_PASSPHRASE'])
    create(db, 'reader', os.environ['MR_TEST_PASSPHRASE'])
"""], check=True)
        with server(["node", "node_modules/vite/bin/vite.js", "preview", "--host", "127.0.0.1",
                     "--port", "5173", "--strictPort"], "http://127.0.0.1:5173"):
            subprocess.run(["node", "tests/phase8.cjs", "downtime"], check=True, timeout=60)
            check("", "tests/phase8.cjs rapid", "tests/phase1.cjs", "tests/phase7.cjs", "tests/phase6.cjs save")
            check(FAILURE, "tests/phase6.cjs restart")
            check(SPECIAL, "tests/phase5.cjs")
            os.environ["MEDISCRIBE_DEMO_MODE"] = "false"
            check(LOAD_ERROR, "tests/phase8.cjs load-error")
