from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    demo_mode: bool = True
    database_url: str = "sqlite:///./mediscribe.db"
    storage_dir: Path = Path("./data/audio")
    device: Literal["auto", "cpu", "cuda"] = "auto"
    whisper_model: str = "openai/whisper-small"
    indic_model: str = "ai4bharat/indic-conformer-600m-multilingual"
    max_upload_mb: int = 100
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    model_config = SettingsConfigDict(env_prefix="MEDISCRIBE_", env_file=".env", extra="ignore")

    @property
    def resolved_device(self) -> str:
        if self.device != "auto":
            return self.device
        try:
            import torch
            return "cuda" if torch.cuda.is_available() else "cpu"
        except ImportError:
            return "cpu"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings
