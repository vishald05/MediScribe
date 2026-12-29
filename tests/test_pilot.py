"""Synthetic, temporary pipeline tests. No participant or reviewer evidence."""
import csv
import json
import sys
import wave

import pytest
from pydantic import ValidationError

from evaluation import pilot as p
from evaluation.metrics import evaluate_records
from evaluation.pilot_schema import Mention, Prediction


def audio(path, n):
    with wave.open(str(path), "wb") as f:
        f.setparams((1, 2, 16000, 0, "NONE", "NONE"))
        f.writeframes((n.to_bytes(2, "little") + bytes(30)) * 100)


def cli(monkeypatch, *args):
    monkeypatch.setattr(sys, "argv", ["pilot", *map(str, args)])
    p.main()


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=p.COLUMNS + p.INTAKE)
        w.writeheader()
        w.writerows(rows)


@pytest.fixture
def inventory(tmp_path):
    sheet = tmp_path / "intake.csv"
    p.init_sheet(sheet)
    rows = p.sheet_rows(sheet, True)
    assert len(rows) == 24
    assert {r["case_type"] for r in rows} == p.CASES
    assert all(not r["consent"] and r["script_review"] == "approved" for r in rows)
    assert rows[1]["scenario_id"] == rows[3]["scenario_id"]
    for n, row in enumerate(rows, 1):
        row.update(recording_id=f"R{n:03}", speaker_id=f"S{n:03}", consultation_id=f"C{(n+1)//2:03}",
                   script_review="approved", consent="granted")
        audio(tmp_path / f"R{n:03}.wav", n)
    write_csv(sheet, rows)
    return sheet


def test_fixture_validation():
    assert len(p.read_rows(p.SHEET.with_name("provisional_marathi_dataset.jsonl"), p.Fixture)) == 30
    assert len(p.read_rows(p.SHEET.with_name("fictional_example.jsonl"), p.Fixture)) == 2
    assert json.loads(p.SHEET.with_name("pilot.schema.json").read_text(encoding="utf8")) == p.PILOT_ROW.json_schema()


def test_synthetic_pairs_cannot_enter_volunteer_freeze(tmp_path, monkeypatch):
    rows = []
    for n in range(1, 11):
        role = "doctor" if n % 2 else "patient"
        name = f"{n:02}_{role}_clear"
        audio(tmp_path / (name + ".wav"), n)
        rows.append(dict(kind="synthetic", use="regression", schema_version="1", language_mix=None,
                         recording_id=f"R{n:03}", speaker_id=f"V{n:03}", speaker_role=role,
                         consultation_id=f"C{(n+1)//2:03}", **p.inspect_audio(tmp_path, name)))
    source = write(tmp_path / "voices.jsonl", *rows)
    cli(monkeypatch, "validate", "synthetic", source, "--audio", tmp_path)
    with pytest.raises(SystemExit):
        cli(monkeypatch, "freeze", "--recordings", source, "--audio", tmp_path, "--out", tmp_path / "split")
    assert not (tmp_path / "split").exists()
    for field, bad in [("consultation_id", "C002"), ("speaker_role", "doctor"),
                       ("speaker_id", "V001"), ("audio_sha256", "0" * 64)]:
        changed = p.read_rows(source, p.SyntheticTurn)
        setattr(changed["R002"], field, bad)
        with pytest.raises(ValueError):
            p.check_synthetic(changed, tmp_path)


@pytest.mark.parametrize("field,value", [
    ("consent", "withdrawn"), ("consent", ""), ("script_review", "pending"),
    ("speaker_role", "unknown"), ("speaker_id", "personal name"),
    ("language_mix", "other"), ("recording_id", "../oops"), ("scenario_id", "G99")])
def test_intake_rejections(inventory, tmp_path, field, value):
    rows = p.sheet_rows(inventory, True)
    rows[0][field] = value
    write_csv(inventory, rows)
    with pytest.raises(ValueError):
        p.prepare(inventory, tmp_path)


def test_missing_and_duplicate_files(inventory, tmp_path):
    path = tmp_path / "R001.wav"
    path.unlink()
    with pytest.raises(ValueError, match="missing"):
        p.prepare(inventory, tmp_path)
    original = (tmp_path / "R002.wav").read_bytes()
    for suffix in (b"", b"extra header metadata"):
        path.write_bytes(original + suffix)
        with pytest.raises(ValueError, match="duplicate hash"):
            p.prepare(inventory, tmp_path)


def test_transitive_leakage_and_impossible_split(inventory, tmp_path):
    rows = p.prepare(inventory, tmp_path)
    # 1-4 share the reversal family. 4-5 share a speaker, 5-6 a consultation.
    rows["R005"].speaker_id = rows["R004"].speaker_id
    rows["R007"].consultation_id = rows["R006"].consultation_id
    rows["R009"].pcm_sha256 = rows["R008"].pcm_sha256
    manifest = p.manifest(rows, 17)
    assert manifest == p.manifest(dict(reversed(list(rows.items()))), 17)
    bins = manifest["splits"]
    assert all(bins.values())
    assert sorted(sum(bins.values(), [])) == sorted(rows)
    assert any({f"R{i:03}" for i in range(1, 11)} <= set(ids) for ids in bins.values())
    for field in ("speaker_id", "consultation_id", "scenario_id", "script_id", "pcm_sha256", "audio_sha256"):
        values = [{getattr(rows[k], field) for k in ids} for ids in bins.values()]
        assert len(set.union(*values)) == sum(map(len, values))
    for r in rows.values():
        r.speaker_id = "S001"
    with pytest.raises(ValueError, match="impossible"):
        p.manifest(rows, 42)


def test_cli_freeze_recheck_and_tamper(inventory, tmp_path, monkeypatch):
    recordings = tmp_path / "rec.jsonl"
    frozen = tmp_path / "heldout.json"
    cli(monkeypatch, "prepare", "--sheet", inventory, "--audio", tmp_path, "--out", recordings)
    args = ["--recordings", recordings, "--audio", tmp_path]
    cli(monkeypatch, "validate", "recordings", recordings, "--audio", tmp_path)
    cli(monkeypatch, "freeze", *args, "--out", frozen)
    cli(monkeypatch, "verify", *args, "--manifest", frozen)
    before = frozen.read_bytes()
    with pytest.raises(SystemExit):
        cli(monkeypatch, "freeze", *args, "--out", frozen, "--seed", 99)
    assert frozen.read_bytes() == before
    obj = json.loads(before)
    obj["splits"]["train"].append(obj["splits"]["heldout"][0])
    with pytest.raises(ValueError, match="mismatch"):
        p.verify(write(tmp_path / "other.json", obj), p.read_rows(recordings, p.Recording))
    audio(tmp_path / "R003.wav", 500)
    with pytest.raises(SystemExit):
        cli(monkeypatch, "verify", *args, "--manifest", frozen)


def write(path, *values):
    path.write_text("".join(json.dumps(x)+"\n" for x in values), encoding="utf8")
    return path


def test_duplicate_keys_ids_unknown_fields(tmp_path):
    row = json.loads(p.SHEET.with_name("fictional_example.jsonl").read_text(encoding="utf8").splitlines()[0])
    path = tmp_path / "example.jsonl"
    for raw in ('{"id":0,"id":1}', "{", "", "\n"):
        path.write_text(raw, encoding="utf8")
        with pytest.raises(ValueError):
            p.read_rows(path, p.Fixture)
    for values in ([row, row], [dict(row, phone="forbidden")]):
        with pytest.raises(ValueError):
            p.read_rows(write(path, *values), p.Fixture)


@pytest.mark.parametrize("field,value", [
    ("status", "positive"), ("english_name", "unknown"), ("duration", "two days"),
    ("duration", "P0D"), ("evidence_ms", {"start": 3, "end": 2})])
def test_bad_labels(field, value):
    mention = dict(english_name="fever", status="denied", duration="P2D", evidence_chars=None, evidence_ms=None)
    mention[field] = value
    with pytest.raises(ValidationError):
        Mention(**mention)


def test_linked_join_and_review_gate(inventory, tmp_path, monkeypatch, capsys):
    # Entirely fabricated unit-test values to exercise the gate in a temporary directory.
    records = p.prepare(inventory, tmp_path)
    frozen = p.manifest(records, 42)
    ids = frozen["splits"]["heldout"]
    references, predictions = [], []
    mention = dict(english_name="fever", status="denied", duration=None,
                   evidence_chars={"start": 0, "end": 3}, evidence_ms={"start": 0, "end": 100})
    for rid in ids:
        base = dict(recording_id=rid, schema_version="1", audio_sha256=records[rid].audio_sha256)
        references.append(dict(base, kind="annotation", reference_transcript="ताप नाही", gold_symptoms=[mention],
                               review_state="adjudicated", annotation_version=1, gold_disagreement=None))
        predictions.append(dict(base, kind="prediction", model_id="unit-test", revision="a"*40, is_demo=False,
                                predicted_transcript="ताप नाही", predicted_symptoms=[mention], predicted_disagreement=None))
    result = tmp_path / "joined.jsonl"
    args = ["join", "--recordings", write(tmp_path/"rec", *(r.model_dump() for r in records.values())),
            "--audio", tmp_path, "--manifest", write(tmp_path/"manifest", frozen),
            "--annotations", write(tmp_path/"ref", *references), "--predictions", write(tmp_path/"pred", *predictions),
            "--split", "heldout", "--out", result]
    cli(monkeypatch, *args)
    assert [json.loads(line)["recording_id"] for line in result.read_text(encoding="utf8").splitlines()] == ids
    from evaluation.evaluate import main as evaluate
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", ["evaluate", "--records", str(result)])
    evaluate()
    assert json.loads(capsys.readouterr().out)["alert_records"] == 0
    monkeypatch.setattr(sys, "argv", ["evaluate", "--records", str(p.SHEET.with_name("fictional_example.jsonl"))])
    with pytest.raises(SystemExit):
        evaluate()
    gold = p.read_rows(tmp_path/"ref", p.Annotation)
    pred = p.read_rows(tmp_path/"pred", Prediction)
    with pytest.raises(ValueError, match="exactly"):
        list(p.joined(records, gold, pred, ids[1:]))
    gold[ids[0]].review_state = "in_review"
    with pytest.raises(ValueError, match="adjudicated"):
        list(p.joined(records, gold, pred, ids))
    bad = dict(predictions[0], is_demo=True)
    with pytest.raises(ValidationError):
        Prediction(**bad)
    with pytest.raises(ValidationError):
        Prediction(**dict(predictions[0], predicted_transcript="x"))
    pred[ids[0]].predicted_symptoms[0].evidence_ms.end = 101
    with pytest.raises(ValueError, match="duration"):
        p.check_linked(pred, records)
    pred[ids[0]].audio_sha256 = "0"*64
    with pytest.raises(ValueError, match="wrong audio"):
        p.check_linked(pred, records)


def test_metrics_respect_repeats_and_recordings():
    mention = dict(english_name="fever", status="reported", duration=None)
    base = dict(reference_transcript="x", predicted_transcript="x", speaker_id="S001",
                speaker_role="patient", gold_disagreement=None, predicted_disagreement=None)
    rows = [dict(base, recording_id="R001", gold_symptoms=[mention, mention], predicted_symptoms=[mention]),
            dict(base, recording_id="R002", gold_symptoms=[], predicted_symptoms=[mention])]
    scores = evaluate_records(rows)
    assert scores.symptom_precision == scores.symptom_recall == scores.negation_accuracy == .5
    assert scores.false_alarms is None and scores.alert_records == 0
    rows[0]["predicted_symptoms"] = []
    assert evaluate_records(rows).symptom_f1 == 0
