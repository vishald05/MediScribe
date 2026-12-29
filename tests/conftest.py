"""Keep API tests isolated from the developer's database and audio."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory

_temp = TemporaryDirectory(ignore_cleanup_errors=True)
_root = Path(_temp.name)
# Keep tmp_path away from shared pytest folders owned by another Windows identity.
os.environ.setdefault("PYTEST_DEBUG_TEMPROOT", str(_root))
os.environ.update(
    MEDISCRIBE_DEMO_MODE="true",
    MEDISCRIBE_DATABASE_URL=f"sqlite:///{(_root / 'test.db').as_posix()}",
    MEDISCRIBE_STORAGE_DIR=str(_root / "clips"),
)


# Scripted clients still use the normal password and session verification paths.
import secrets
from fastapi.testclient import TestClient as Client


def local_client(app):
    return Client(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000),
                  headers={"X-MediScribe":"1"})


def signed_client(app):
    from app.accounts import create
    from app.db import SessionLocal
    username, password = secrets.token_hex(8), secrets.token_urlsafe(24)
    with SessionLocal.begin() as db:
        create(db, username, password)
    client = local_client(app)
    assert client.post("/auth/login", json=dict(username=username, password=password)).is_success
    return client
