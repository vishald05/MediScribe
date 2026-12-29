"""Local one- or two-recording Marathi smoke test. JSON Lines on stdout."""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

from .audio import AudioError, RATE, decode
from .config import get_settings
from .models import CHECKPOINTS, ModelUnavailable, infer


def run(paths):
    settings = get_settings()
    if settings.demo_mode:
        print("Refusing demo mode. Use start-real.cmd with WAV paths.", file=sys.stderr)
        return 2
    failed = False
    previous = {}
    first = None
    for index, path in enumerate(paths, 1):
        try:
            if path.suffix.lower() != ".wav":
                raise AudioError("Expected a WAV recording.")
            audio = decode(path)
            if first is not None and np.array_equal(first, audio):
                raise AudioError("Second recording has identical PCM. Supply a different sentence.")
            first = audio
        except AudioError as exc:
            print(f"Clip {index}: {exc}", file=sys.stderr)
            failed = True
            continue
        for name, (repo, revision) in CHECKPOINTS.items():
            record = dict(clip=index, file=path.name, model=name, model_id=repo,
                          revision=revision, device=settings.resolved_device,
                          is_demo=False, sample_rate=RATE, seconds=len(audio) / RATE,
                          latency_ms=None)
            try:
                text, latency = infer(name, audio)
                record.update(transcript=text, latency_ms=latency)
                if previous.get(name) == text:
                    record["error"] = "Identical output for distinct recordings. Investigate before acceptance."
                    failed = True
                previous[name] = text
            except ModelUnavailable as exc:
                record["error"] = str(exc)
                failed = True
            print(json.dumps(record, ensure_ascii=False), flush=True)
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wav", type=Path, help="Authorized fictional Marathi WAV")
    parser.add_argument("second", nargs="?", type=Path, help="Different Marathi sentence")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(run([args.wav] + ([args.second] if args.second else [])))
