"""Prepare and freeze local pilot data. See docs/PHASE3.md."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import wave

from pydantic import ValidationError

from .pilot_schema import Annotation, Fixture, Intake, PILOT_ROW, Prediction, Recording, SyntheticTurn

SPLITS = ("train", "dev", "heldout")
KINDS = {"fixtures": Fixture, "recordings": Recording, "synthetic": SyntheticTurn,
         "annotations": Annotation, "predictions": Prediction}
SHEET = Path(__file__).with_name("pilot_scripts.csv")
COLUMNS = ("script_id", "scenario_id", "speaker_role", "language_mix", "case_type",
           "condition", "script_mr", "script_review", "review_comment")
INTAKE = ("recording_id", "speaker_id", "consultation_id", "consent")
CASES = {"positive", "negative", "uncertain", "multi-symptom", "repeated-mention",
         "doctor-question", "code-mixed", "noisy"}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def write_new(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as target:
        target.write(text)


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def validate(model, data, line):
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        field = ".".join(map(str, error["loc"])) or "row"
        raise ValueError(f"line {line}: {field}: {error['msg']}") from None


def read_rows(path, model):
    rows = {}
    with path.open(encoding="utf-8-sig") as source:
        for line, raw in enumerate(source, 1):
            try:
                value = json.loads(raw, object_pairs_hook=unique_object)
            except ValueError:
                raise ValueError(f"line {line}: malformed JSON or duplicate key") from None
            row = validate(model, value, line)
            key = row.id if model is Fixture else row.recording_id
            if key in rows:
                raise ValueError(f"line {line}: duplicate ID {key}")
            rows[key] = row
    if not rows:
        raise ValueError("empty input")
    return rows


def inspect_audio(root, rid):
    path = root / (rid + ".wav")
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{rid}: missing audio or symbolic link")
    try:
        with wave.open(str(path), "rb") as wav:
            if (wav.getnchannels(), wav.getframerate(), wav.getsampwidth()) != (1, 16000, 2):
                raise ValueError(f"{rid}: require mono 16 kHz PCM16")
            count = wav.getnframes()
            if not 0 < count <= 480000:
                raise ValueError(f"{rid}: duration outside (0, 30] seconds")
            pcm = wav.readframes(count)
            if len(pcm) != count * 2 or not any(pcm):
                raise ValueError(f"{rid}: truncated or silent WAV")
    except (wave.Error, EOFError):
        raise ValueError(f"{rid}: unreadable WAV") from None
    return dict(audio_file=path.name, audio_sha256=digest(path.read_bytes()),
                pcm_sha256=digest(pcm), samples=count)


def check_synthetic(rows, root):
    """Check the ordered five-pair set with distinct voices confirmed by its owner."""
    if len(rows) != 10:
        raise ValueError("expected ten synthetic turns")
    voices, hashes = set(), set()
    for n, row in enumerate(rows.values(), 1):
        role = "doctor" if n % 2 else "patient"
        stem = f"{n:02}_{role}_clear"
        if (row.recording_id != f"R{n:03}" or row.speaker_role != role
                or row.consultation_id != f"C{(n + 1) // 2:03}"):
            raise ValueError(f"incorrect pair or speaker role at turn {n}")
        if row.speaker_id in voices or row.pcm_sha256 in hashes:
            raise ValueError(f"duplicate voice ID or audio at turn {n}")
        voices.add(row.speaker_id)
        hashes.add(row.pcm_sha256)
        for field, actual in inspect_audio(root, stem).items():
            if getattr(row, field) != actual:
                raise ValueError(f"{stem}: {field} mismatch")


def check_recordings(rows, root):
    seen = {}
    families = {}
    for rid, row in rows.items():
        if families.setdefault(row.script_id, row.scenario_id) != row.scenario_id:
            raise ValueError(f"{rid}: conflicting scenario for script")
        for field, actual in inspect_audio(root, rid).items():
            if getattr(row, field) != actual:
                raise ValueError(f"{rid}: {field} mismatch")
        for sha in (row.audio_sha256, row.pcm_sha256):
            if sha in seen:
                raise ValueError(f"duplicate hash: {rid} and {seen[sha]}")
            seen[sha] = rid


def sheet_rows(path, intake=False):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != COLUMNS + (INTAKE if intake else ()):
            raise ValueError("unexpected sheet columns")
        rows = list(reader)
    if not rows:
        raise ValueError("empty sheet")
    for i, row in enumerate(rows, 2):
        if None in row or None in row.values() or not row["script_mr"].strip() or row["case_type"] not in CASES:
            raise ValueError(f"line {i}: invalid sheet entry")
    return rows


def init_sheet(path):
    rows = sheet_rows(SHEET)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS + INTAKE)
        writer.writeheader()
        writer.writerows(rows)


def prepare(sheet, root):
    rows = {}
    scripts = {s["script_id"]: s for s in sheet_rows(SHEET)}
    for i, item in enumerate(sheet_rows(sheet, True), 2):
        ref = scripts.get(item["script_id"])
        if not ref or any(ref[k] != item[k] for k in COLUMNS[:-2]):
            raise ValueError(f"line {i}: script or grouping differs from master")
        values = {k: item[k] for k in (*INTAKE, "script_id", "scenario_id", "speaker_role",
                                      "language_mix", "condition", "script_review")}
        # Validate identifiers and eligibility before deriving any local path.
        rid = validate(Intake, values, i).recording_id
        if rid in rows:
            raise ValueError(f"line {i}: duplicate ID {rid}")
        rows[rid] = Recording(**values, kind="recording", schema_version="1", **inspect_audio(root, rid))
    check_recordings(rows, root)
    return rows


def check_linked(rows, recordings):
    for rid, row in rows.items():
        recording = recordings.get(rid)
        if not recording or row.audio_sha256 != recording.audio_sha256:
            raise ValueError(f"{rid}: missing recording or wrong audio hash")
        mentions = row.gold_symptoms if isinstance(row, Annotation) else row.predicted_symptoms
        for mention in mentions:
            if mention.evidence_ms and mention.evidence_ms.end * 16 > recording.samples:
                raise ValueError(f"{rid}: evidence exceeds audio duration")
    if len({(r.model_id, r.revision) for r in rows.values() if isinstance(r, Prediction)}) > 1:
        raise ValueError("use one model and revision per prediction file")


def manifest(rows, seed):
    # Connected components, including indirect links through other recordings.
    groups = {}
    links = {}
    for rid in sorted(rows):
        row = rows[rid]
        keys = [(field, getattr(row, field)) for field in
                ("speaker_id", "consultation_id", "scenario_id", "script_id", "audio_sha256", "pcm_sha256")]
        component = {rid}
        for key in keys:
            if key in links:
                component.update(groups[links[key]])
            links[key] = rid
        for member in component:
            groups[member] = component
    components = {tuple(sorted(group)) for group in groups.values()}
    if len(components) < 3:
        raise ValueError(f"impossible split: {len(components)} independent groups; need at least 3")
    ordered = sorted(components, key=lambda group: (-len(group), digest(canonical([seed, group]).encode())))
    targets = dict(zip(SPLITS, (70, 15, 15)))
    assigned = {name: [] for name in SPLITS}
    for i, group in enumerate(ordered):
        empty = [name for name in SPLITS if not assigned[name]]
        choices = empty if len(ordered) - i == len(empty) else SPLITS
        split = max(choices, key=lambda name: targets[name]*len(rows) - 100*len(assigned[name]))
        assigned[split].extend(group)
    return {"algorithm": "connected-v1", "seed": seed, "target_percent": targets,
            "splits": {s: sorted(ids) for s, ids in assigned.items()},
            "row_sha256": {rid: digest(canonical(row.model_dump()).encode()) for rid, row in rows.items()}}


def verify(path, rows):
    frozen = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    if not isinstance(frozen, dict) or type(frozen.get("seed")) is not int:
        raise ValueError("invalid manifest")
    expected = manifest(rows, frozen["seed"])
    if canonical(frozen) != canonical(expected):
        raise ValueError("frozen manifest mismatch: changed inventory or split leakage")
    return expected


def joined(records, annotations, predictions, ids):
    check_linked(annotations, records)
    check_linked(predictions, records)
    if not ids or len(set(ids)) != len(ids) or set(predictions) != set(ids):
        raise ValueError("prediction IDs must exactly match the requested split")
    if set(annotations) != set(ids):
        raise ValueError("annotation IDs must exactly match the requested split")
    for rid in ids:
        gold = annotations.get(rid)
        if not gold or gold.review_state != "adjudicated":
            raise ValueError(f"{rid}: adjudicated annotation required")
        pred = predictions[rid]
        identity = records[rid].model_dump(include={"speaker_id", "speaker_role", "consultation_id"})
        yield {**identity, **gold.model_dump(exclude={"kind"}), **pred.model_dump(exclude={"kind"})}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for action in ("init", "schema", "prepare", "validate", "freeze", "verify", "join"):
        sub = commands.add_parser(action)
        if action in ("init", "prepare", "freeze", "join"):
            sub.add_argument("--out", type=Path, required=True)
        if action == "prepare":
            sub.add_argument("--sheet", type=Path, required=True)
        if action == "validate":
            sub.add_argument("kind", choices=KINDS)
            sub.add_argument("file", type=Path)
        if action not in ("init", "schema"):
            sub.add_argument("--audio", type=Path, default=Path("data/pilot/audio"))
        if action in ("validate", "freeze", "verify", "join"):
            sub.add_argument("--recordings", type=Path, required=action != "validate")
        if action == "freeze":
            sub.add_argument("--seed", type=int, default=42)
        if action in ("verify", "join"):
            sub.add_argument("--manifest", type=Path, required=True)
        if action == "join":
            sub.add_argument("--annotations", type=Path, required=True)
            sub.add_argument("--predictions", type=Path, required=True)
            sub.add_argument("--split", choices=SPLITS, required=True)
    args = parser.parse_args()
    try:
        if args.command == "schema":
            print(json.dumps(PILOT_ROW.json_schema(), indent=2))
            return
        if args.command == "init":
            init_sheet(args.out)
            return
        if args.command == "prepare":
            records = prepare(args.sheet, args.audio)
            write_new(args.out, "".join(canonical(records[k].model_dump())+"\n" for k in sorted(records)))
        elif args.command == "validate":
            records = read_rows(args.file, KINDS[args.kind])
            if args.kind == "recordings":
                check_recordings(records, args.audio)
            elif args.kind == "synthetic":
                check_synthetic(records, args.audio)
            elif args.kind != "fixtures":
                if args.recordings is None:
                    parser.error("--recordings is required for linked data")
                source = read_rows(args.recordings, Recording)
                check_recordings(source, args.audio)
                check_linked(records, source)
        else:
            records = read_rows(args.recordings, Recording)
            check_recordings(records, args.audio)
            if args.command == "freeze":
                result = manifest(records, args.seed)
                write_new(args.out, canonical(result)+"\n")
            else:
                result = verify(args.manifest, records)
                if args.command == "join":
                    ids = result["splits"][args.split]
                    # A pilot annotation file can cover all splits. Verify it before selection.
                    annotations = read_rows(args.annotations, Annotation)
                    check_linked(annotations, records)
                    selected = {rid: annotations[rid] for rid in ids if rid in annotations}
                    items = joined(records, selected, read_rows(args.predictions, Prediction), ids)
                    write_new(args.out, "".join(canonical(r)+"\n" for r in items))
            print({s: len(result["splits"][s]) for s in SPLITS})
        print(f"{args.command}: {len(records)} inventory or input rows checked")
    except (ValueError, OSError) as exc:
        parser.error(exc.strerror if isinstance(exc, OSError) else str(exc))


if __name__ == "__main__":
    main()
