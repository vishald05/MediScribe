"""Bounded local decoding shared by the API and smoke test."""
import subprocess
from pathlib import Path

import numpy as np

RATE = 16_000
MAX_SECONDS = 30


class AudioError(ValueError):
    pass


def decode(path: Path, *, container=None) -> np.ndarray:
    if not path.is_file():
        raise AudioError("Recording not found.")
    if not path.stat().st_size:
        raise AudioError("Empty recording.")
    # Read slightly beyond Whisper's context to reject rather than truncate.
    # No playlist, network or external file inputs from uploaded media.
    try:
        with path.open("rb") as source:
            result = subprocess.run([
                "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1",
                "-max_alloc", "67108864", "-analyzeduration", "5000000", "-probesize", "4194304",
                "-protocol_whitelist", "pipe", "-format_whitelist",
                "wav,flac,mp3,ogg,matroska,webm,mov,mp4,m4a,3gp,3g2,mj2,aac",
                *(["-f", container] if container else []),
                "-i", "pipe:0", "-map", "0:a:0", "-t", str(MAX_SECONDS + 0.1),
                "-ac", "1", "-ar", str(RATE), "-f", "f32le", "pipe:1",
            ], stdin=source, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30, check=True)
    except FileNotFoundError as exc:
        raise AudioError("FFmpeg is required on PATH.") from exc
    except (subprocess.SubprocessError, OSError) as exc:
        raise AudioError("Unsupported codec, corrupt or unreadable recording.") from exc
    pcm = np.frombuffer(result.stdout, dtype="<f4").copy()
    if not pcm.size or not np.isfinite(pcm).all():
        raise AudioError("Empty or invalid audio.")
    if pcm.size > RATE * MAX_SECONDS:
        raise AudioError("Recording exceeds 30 seconds. Split it before processing.")
    if np.max(np.abs(pcm)) < 1e-4:
        raise AudioError("Silent recording. Record a spoken sentence.")
    return pcm
