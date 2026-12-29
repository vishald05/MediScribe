"""Convert saved Phase 2 paired outputs to local prediction files. Never infer a reference."""
import argparse
import json
from pathlib import Path

from app.nlp import extract_symptoms
from .metrics import clean, normalize_duration
from .pilot import (canonical, check_linked, check_synthetic, joined, read_rows,
                    unique_object, validate, write_new)
from .pilot_schema import Annotation, Prediction, SyntheticTurn

MODELS = ("whisper", "indic_conformer")


def convert(records, pairs):
    files = {r.audio_file: r for r in records.values()}
    results = {model: {} for model in MODELS}
    seen = set()
    for line, pair in enumerate(pairs, 1):
        turns = [files[name] for name in pair["files"]]
        by_role = {r.speaker_role: r for r in turns}
        if (len(turns) != 2 or set(by_role) != {"doctor", "patient"}
                or len({r.consultation_id for r in turns}) != 1):
            raise ValueError("expected one doctor and patient from the same consultation")
        clips, pending, flagged = {}, {}, set()
        for t in pair["transcripts"]:
            role, model, clip = t["speaker_role"], t["model"], t["clip_id"]
            if (not isinstance(clip, str) or not clip or clip in seen or model not in MODELS
                    or clips.setdefault(clip, role) != role or (role, model) in pending
                    or t["is_demo"] is not False or not isinstance(t["transcript"], str)):
                raise ValueError("invalid, duplicate or demo transcript")
            pending[role, model] = t["transcript"]
        if len(clips) != 2 or set(pending) != {(r, m) for r in by_role for m in MODELS}:
            raise ValueError("expected two models per source clip")
        seen.update(clips)
        if not isinstance(pair["disagreements"], list):
            raise ValueError("expected an explicit list of flags")
        for flag in pair["disagreements"]:
            linked = set()
            for model in MODELS:
                side = flag[model]
                if side is not None:
                    clip = side["source_audio_clip_id"]
                    if clips[clip] != side["speaker_role"] or side["source_model"] != model:
                        raise ValueError("flag source mismatch")
                    linked.add(clip)
            if len(linked) != 1:
                raise ValueError("flag must identify exactly one source")
            flagged.update(linked)
        for clip, role in clips.items():
            turn = by_role[role]
            rid = turn.recording_id
            for model in MODELS:
                if rid in results[model]:
                    raise ValueError("duplicate recording ID")
                info = pair["models"][model]
                text = pending[role, model]
                symptoms = [dict(english_name=s.english_name, status=s.status,
                                 duration=normalize_duration(s.duration), evidence_chars=None, evidence_ms=None)
                            for s in extract_symptoms(text, role, clip, model)]
                results[model][rid] = validate(Prediction, dict(
                    kind="prediction", schema_version="1", recording_id=rid, audio_sha256=turn.audio_sha256,
                    model_id=info["model_id"], revision=info["revision"], is_demo=False,
                    predicted_transcript=text, predicted_symptoms=symptoms,
                    predicted_disagreement=clip in flagged), line)
    for rows in results.values():
        if rows.keys() != records.keys():
            raise ValueError("unmatched recording IDs")
        check_linked(rows, records)
    if len({next(iter(rows.values())).model_id for rows in results.values()}) != 2:
        raise ValueError("expected distinct models")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--pairs", type=Path, required=True)
    parser.add_argument("--annotations", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        records = read_rows(args.inventory, SyntheticTurn)
        check_synthetic(records, args.audio)
        with args.pairs.open(encoding="utf-8-sig") as source:
            results = convert(records, (json.loads(line, object_pairs_hook=unique_object) for line in source))
        outputs = {m: [rows[k].model_dump() for k in records] for m, rows in results.items()}
        if args.annotations:
            gold = read_rows(args.annotations, Annotation)
            for model, rows in results.items():
                outputs[model + ".joined"] = list(joined(records, gold, rows, sorted(records)))
        args.out.mkdir(parents=True, exist_ok=False)
        for name, rows in outputs.items():
            write_new(args.out / (name + ".jsonl"), "".join(canonical(r)+"\n" for r in rows))
        a, b = results.values()
        print(json.dumps(dict(mode="synthetic_regression", recordings=len(records),
                              predictions=len(a)+len(b), flagged_records=sum(r.predicted_disagreement for r in a.values()),
                              transcript_mismatches=sum(clean(a[k].predicted_transcript) != clean(b[k].predicted_transcript)
                                                        for k in records), joined=bool(args.annotations))))
    except (KeyError, TypeError, AttributeError):
        parser.error("missing or unmatched source file, clip, role or model field")
    except (ValueError, OSError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))


if __name__ == "__main__":
    main()
