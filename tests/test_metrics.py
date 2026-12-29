"""Small, hand-counted cases. All audio-shaped rows below are unit inputs only."""
import json
from pathlib import Path
import sys

import pytest

from evaluation.convert import convert
from evaluation.evaluate import audio_rows, main, text_rows
from evaluation.metrics import (alert_scores, character_error_rate, compare_models,
                                evaluate_records, normalize_duration, symptom_metrics, word_error_rate)
from evaluation.pilot import Annotation, joined
from evaluation.pilot_schema import SyntheticTurn


def mention(name="fever", status="reported", duration=None):
    return dict(english_name=name, status=status, duration=duration, evidence_chars=None, evidence_ms=None)


def row(n, ref="a", hyp="a", gold=(), pred=()):
    return dict(recording_id=f"R{n:03}", speaker_id=f"S{n:03}", speaker_role="patient",
                consultation_id="C001", schema_version="1", audio_sha256=str(n)*64,
                review_state="adjudicated", annotation_version=1, model_id="one", revision="a"*40,
                is_demo=False, reference_transcript=ref, predicted_transcript=hyp,
                gold_symptoms=list(gold), predicted_symptoms=list(pred),
                gold_disagreement=None, predicted_disagreement=False)


def write(path, rows):
    path.write_text("".join(json.dumps(r)+"\n" for r in rows), encoding="utf8")
    return path


def test_swap_two_outputs_loses_credit():
    fever, cough = [mention()], [mention("cough")]
    a = row(1, "hot", "hot", fever, fever)
    b = row(2, "dry", "dry", cough, cough)
    assert evaluate_records([a, b]).symptoms["exact"]["tp"] == 2
    for key in ("predicted_symptoms", "predicted_transcript"):
        a[key], b[key] = b[key], a[key]
    report = evaluate_records([a, b])
    assert report.words["substitutions"] == 2
    assert report.symptoms["detection"] == dict(tp=0, fp=2, fn=2, precision=0, recall=0, f1=0)
    assert report.symptoms["exact"]["tp"] == report.symptoms["status_correct"] == 0
    assert report.negation_accuracy == 0
    # Independent grouping also prevents transfer between speakers in the low-level scorer.
    assert symptom_metrics([a, dict(b, recording_id=a["recording_id"])])["detection"]["tp"] == 0


def test_multiplicity_polarity_and_missing_positive():
    yes, no = mention(), mention(status="denied")
    metrics = symptom_metrics([row(1, gold=[yes, no, no], pred=[no, yes])])
    assert metrics["exact"] == dict(tp=2, fp=0, fn=1, precision=1, recall=2/3, f1=4/5)
    assert metrics["missed_negations"] == 1
    assert metrics["gold_denied"] == 2
    missing = symptom_metrics([row(1, gold=[yes], pred=[])])
    assert missing["status_accuracy_all_gold"] == missing["negation_accuracy"] == 0
    assert missing["status_accuracy_on_detected"] is None
    assert missing["detection"]["f1"] == 0
    assert symptom_metrics([row(1)])["exact"]["f1"] is None


def test_independent_axes():
    gold = [mention(status="denied", duration="दोन दिवस"), mention("cough", duration="P1D"),
            mention("cold", duration="PT2H")]
    pred = [mention(duration="२ दिवस"), mention("cough", duration="P2D"), mention("rash", duration="P3D")]
    scores = symptom_metrics([row(1, gold=gold, pred=pred)])
    assert scores["detection"]["tp"] == 2 and scores["exact"]["tp"] == 0
    assert scores["status_accuracy_on_detected"] == 1/2
    assert scores["status_accuracy_all_gold"] == 1/3
    assert scores["missed_negations"] == 1
    assert scores["duration"] == dict(known=3, correct=1, missing=1, wrong=1, spurious=1, accuracy_known=1/3)
    assert {normalize_duration(t) for t in ("दोन दिवसांपासून", "2 दिवस", "२ दिवस", "P2D")} == {"P2D"}
    assert normalize_duration("दोन तास") == "PT2H"
    assert normalize_duration("कालपासून") != "P1D"


def test_raw_rates_and_empty_outputs():
    # a b -> a c substitutes b, d -> empty deletes d, empty -> x inserts x.
    summary = evaluate_records([row(1, "a b", "a c"), row(2, "d", ""), row(3, "", "x"), row(4, "", "")])
    expected = dict(errors=3, substitutions=1, deletions=1, insertions=1, macro_records=2)
    assert summary.words == dict(expected, reference_units=3, corpus_rate=1, macro_record_rate=.75)
    assert summary.characters == dict(expected, reference_units=4, corpus_rate=.75, macro_record_rate=2/3)
    empty = evaluate_records([row(1, "", "a b")])
    assert empty.words["corpus_rate"] is empty.words["macro_record_rate"] is None
    assert empty.words["insertions"] == 2
    assert word_error_rate("", "") is character_error_rate("", "x") is None
    assert word_error_rate("a", "a b c") == 2


def test_alerts():
    with pytest.raises(ValueError):
        alert_scores([True, False], [True])
    with pytest.raises(ValueError):
        alert_scores([True], [None])
    assert alert_scores([True, True, False, False], [True, False, True, False]) == dict(
        tp=1, tn=1, false_alarms=1, missed_errors=1, precision=.5, recall=.5)
    with pytest.raises(ValueError):
        evaluate_records([dict(row(1), gold_disagreement=True, predicted_disagreement=None)])


def test_paired_cli_shared_error_is_missed(tmp_path, monkeypatch, capsys):
    rows = [row(1, "a", "x"), dict(row(2), predicted_disagreement=True), row(3, gold=[mention()])]
    other = [dict(r, model_id="two") for r in reversed(rows)]
    other[1]["predicted_transcript"] = "b"
    paths = [str(write(tmp_path / str(i), data)) for i, data in enumerate((rows, other))]
    monkeypatch.setattr(sys, "argv", ["evaluate", "--records", paths[0], "--compare", paths[1]])
    main()
    result = json.loads(capsys.readouterr().out)
    assert result["comparison"] == dict(
        records=3, model_mismatches=1, transcript_mismatches=1, symptom_mismatches=0,
        reference_errors=3, transcript_error_records=2, symptom_error_records=1,
        both_wrong=2, identical_wrong_outputs=2,
        error_alerts=dict(tp=1, tn=0, false_alarms=0, missed_errors=2, precision=1, recall=1/3))
    a, b = audio_rows(Path(paths[0])), audio_rows(Path(paths[1]))
    b["R001"]["speaker_id"] = "S099"
    with pytest.raises(ValueError, match="identity"):
        compare_models(a, b)
    del b["R001"]
    with pytest.raises(ValueError, match="IDs"):
        compare_models(a, b)


def test_missing_and_duplicate_inputs(tmp_path):
    path = tmp_path / "in"
    with pytest.raises(ValueError, match="duplicate"):
        audio_rows(write(path, [row(1), row(1)]))
    for field in row(1):
        invalid = row(1)
        del invalid[field]
        with pytest.raises(ValueError, match=field):
            audio_rows(write(path, [invalid]))
    for invalid in (dict(row(1), is_demo=True), dict(row(1), review_state="draft"),
                    dict(row(1), predicted_symptoms=[dict(mention(), status="positive")])):
        with pytest.raises(ValueError):
            audio_rows(write(path, [invalid]))


def test_converter_and_id_join():
    records, transcripts = {}, []
    models = {"whisper": dict(model_id="one", revision="a"*40),
              "indic_conformer": dict(model_id="two", revision="b"*40)}
    for n, role in enumerate(("doctor", "patient"), 1):
        rid = f"R{n:03}"
        records[rid] = SyntheticTurn(kind="synthetic", schema_version="1", use="regression",
            recording_id=rid, consultation_id="C001", speaker_id=f"V{n:03}", speaker_role=role,
            language_mix="mr", audio_file=f"{n:02}_{role}_clear.wav", audio_sha256=str(n)*64,
            pcm_sha256=str(n)*64, samples=100)
        for model in models:
            transcripts.append(dict(model=model, transcript="ताप नाही" if n == 2 else "",
                                    clip_id=str(n), speaker_role=role, is_demo=False))
    pair = dict(files=[r.audio_file for r in records.values()], models=models,
                transcripts=transcripts[::-1], disagreements=[])
    predictions = convert(records, [pair])["whisper"]
    annotations = {k: Annotation(kind="annotation", schema_version="1", audio_sha256=v.audio_sha256,
                    recording_id=k, annotation_version=1, review_state="adjudicated", reference_transcript="",
                    gold_symptoms=[], gold_disagreement=None) for k, v in records.items()}
    rows = list(joined(records, annotations, predictions, list(records)))
    with pytest.raises(ValueError, match="annotation IDs"):
        list(joined(records, annotations, {"R001": predictions["R001"]}, ["R001"]))
    with pytest.raises(ValueError, match="prediction IDs"):
        list(joined(records, annotations, predictions, ["R001", "R002", "R001"]))
    assert rows[0]["predicted_symptoms"] == []
    assert rows[1]["speaker_id"] == "V002" and rows[1]["predicted_symptoms"] == [mention(status="denied")]
    with pytest.raises(ValueError, match="duplicate"):
        convert(records, [pair, pair])
    with pytest.raises(ValueError):
        convert(records, [dict(pair, transcripts=transcripts[:-1])])
    transcripts[0]["is_demo"] = True
    with pytest.raises(ValueError):
        convert(records, [pair])


def test_original_text_fixture_audit(monkeypatch, capsys):
    path = Path(__file__).parents[1] / "evaluation/provisional_marathi_dataset.jsonl"
    rows = list(text_rows(path))
    # Phase 5 development audit. The historical Phase 4 error counts are in docs/PHASE4.md.
    for r in rows:
        s = symptom_metrics([r])
        assert s["exact"]["tp"] == len(r["gold_symptoms"])
        assert s["detection"]["fn"] == s["status_wrong_on_detected"] == 0
        assert s["missed_negations"] == s["duration"]["missing"] == 0
    monkeypatch.setattr(sys, "argv", ["evaluate", "--text", str(path)])
    main()
    report = json.loads(capsys.readouterr().out)
    assert set(report) == {"mode", "records", "symptoms"}
    assert report["mode"] == "text_only_nlp" and report["records"] == 30
    s = report["symptoms"]
    assert (s["gold"], s["predicted"], s["gold_denied"], s["polarity_correct"]) == (42, 42, 12, 42)
    assert s["detection"] == s["exact"] == dict(tp=42, fp=0, fn=0, precision=1, recall=1, f1=1)
    assert s["duration"] == dict(known=8, correct=8, missing=0, wrong=0, spurious=0, accuracy_known=1)
