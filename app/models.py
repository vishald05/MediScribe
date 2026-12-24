"""Lazy model adapters. Checkpoints are never downloaded at import time."""

from functools import lru_cache
from pathlib import Path

import numpy as np

from .config import get_settings


class ModelUnavailable(RuntimeError):
    pass


def _load_audio(path: Path) -> tuple[np.ndarray, int]:
    # FFmpeg is the browser-format compatibility path (WebM/MP3/M4A/Ogg/etc.).
    # WAV/FLAC can use soundfile directly, but the fallback also handles unusual
    # codecs consistently and keeps both model adapters on identical PCM input.
    try:
        import soundfile as sf
        audio, rate = sf.read(path, dtype="float32", always_2d=False)
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        return audio, rate
    except Exception:
        import subprocess
        completed = subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", "16000", "pipe:1"],
            check=True, capture_output=True,
        )
        return np.frombuffer(completed.stdout, dtype=np.float32), 16000


def _resample(audio: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate == target_rate:
        return audio
    import torch
    import torchaudio.functional as AF
    return AF.resample(torch.from_numpy(audio), source_rate, target_rate).numpy()


class WhisperAdapter:
    name = "whisper"
    def __init__(self):
        settings = get_settings()
        try:
            import torch
            from transformers import WhisperForConditionalGeneration, WhisperProcessor
            self.processor = WhisperProcessor.from_pretrained(settings.whisper_model)
            self.model = WhisperForConditionalGeneration.from_pretrained(settings.whisper_model).to(settings.resolved_device)
            self.model.eval()
            self.torch = torch
        except Exception as exc:
            raise ModelUnavailable(f"Whisper unavailable: {exc}") from exc

    def transcribe(self, path: Path) -> str:
        audio, rate = _load_audio(path)
        audio = _resample(audio, rate, 16_000)
        inputs = self.processor(audio, sampling_rate=16_000, return_tensors="pt").input_features.to(self.model.device)
        forced = self.processor.get_decoder_prompt_ids(language="marathi", task="transcribe")
        with self.torch.no_grad():
            ids = self.model.generate(inputs, forced_decoder_ids=forced)
        return self.processor.batch_decode(ids, skip_special_tokens=True)[0].strip()


class IndicConformerAdapter:
    name = "indic_conformer"
    def __init__(self):
        settings = get_settings()
        try:
            import torch
            from transformers import AutoModelForCTC, AutoProcessor
            self.processor = AutoProcessor.from_pretrained(settings.indic_model, trust_remote_code=True)
            self.model = AutoModelForCTC.from_pretrained(settings.indic_model, trust_remote_code=True).to(settings.resolved_device)
            self.model.eval()
            self.torch = torch
        except Exception as exc:
            raise ModelUnavailable(f"IndicConformer unavailable: {exc}") from exc

    def transcribe(self, path: Path) -> str:
        audio, rate = _load_audio(path)
        audio = _resample(audio, rate, 16_000)
        inputs = self.processor(audio, sampling_rate=16_000, return_tensors="pt")
        values = inputs.input_values.to(self.model.device)
        with self.torch.no_grad():
            logits = self.model(values).logits
        ids = self.torch.argmax(logits, dim=-1)
        return self.processor.batch_decode(ids)[0].strip()


@lru_cache(maxsize=1)
def whisper_model() -> WhisperAdapter:
    return WhisperAdapter()


@lru_cache(maxsize=1)
def indic_model() -> IndicConformerAdapter:
    return IndicConformerAdapter()
