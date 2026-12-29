"""Evaluate provisional text or adjudicated, joined audio rows. See docs/PHASE4.md."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field

from app.nlp import extract_symptoms
from .metrics import compare_models, evaluate_records, symptom_metrics
from .pilot import read_rows
from .pilot_schema import Annotation, Fixture, Prediction, Role


class Joined(Annotation, Prediction):
    # Both halves share the same recording_id and audio_sha256 after pilot.join.
    kind: Literal["joined"] = "joined"
    review_state: Literal["adjudicated"]
    speaker_id: Annotated[str, Field(pattern=r"^[SV][0-9]{3,8}$")]
    consultation_id: Annotated[str, Field(pattern=r"^C[0-9]{3,8}$")]
    speaker_role: Role


def audio_rows(path):
    items = read_rows(path, Joined)
    if len({(r.model_id, r.revision) for r in items.values()}) != 1:
        raise ValueError("expected one checkpoint per file")
    return {k: r.model_dump() for k, r in items.items()}


def text_rows(path):
    for key, fixture in read_rows(path, Fixture).items():
        predictions = extract_symptoms(fixture.text, "patient", key, "text")
        yield dict(recording_id=key, speaker_id=key, speaker_role="patient",
                   gold_symptoms=[m.model_dump() for m in fixture.gold_symptoms],
                   predicted_symptoms=[m.model_dump(include={"english_name", "status", "duration"})
                                       for m in predictions])


def audio_report(rows):
    first = next(iter(rows.values()))
    return dict(model_id=first["model_id"], revision=first["revision"],
                **asdict(evaluate_records(list(rows.values()))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--records", type=Path)
    mode.add_argument("--text", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    try:
        if args.text:
            if args.compare:
                parser.error("--compare requires --records")
            rows = list(text_rows(args.text))
            report = dict(mode="text_only_nlp", records=len(rows), symptoms=symptom_metrics(rows))
        else:
            first = audio_rows(args.records)
            report = audio_report(first)
            if args.compare:
                second = audio_rows(args.compare)
                report = dict(models=[report, audio_report(second)], comparison=compare_models(first, second))
    except (ValueError, OSError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
