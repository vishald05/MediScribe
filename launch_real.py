"""Serve the isolated real API and built React client on one loopback port."""
import uvicorn
from fastapi.staticfiles import StaticFiles

from app.config import get_settings


if __name__ == "__main__":
    settings = get_settings()
    if settings.demo_mode or settings.database_url != "sqlite:///./data/phase2.db" or (
        settings.storage_dir.as_posix() != "data/phase2-audio"
    ):
        raise SystemExit("Run start-real.cmd to select isolated real mode.")
    from app.main import app

    app.mount("/", StaticFiles(directory="dist-real", html=True))
    uvicorn.run(app, host="127.0.0.1", port=8001, access_log=False, proxy_headers=False)
