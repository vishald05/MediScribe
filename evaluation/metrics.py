from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _edit_distance(reference: list[Any], hypothesis: list[Any]) -> int:
    previous = list(range(len(hypothesis) + 1))
    for row, expected in enumerate(reference, 1):
        current = [row]
        for column, observed in enumerate(hypothesis, 1):
            current.append(min(
                current[-1] + 1,
                previous[column] + 1,
                previous[column - 1] + (expected != observed),
            ))
        previous = current
    return previous[-1]


def word_error_rate(reference: str, hypothesis: str) -> float:
    expected = reference.split()
    observed = hypothesis.split()
    return _edit_distance(expected, observed) / max(len(expected), 1)


def character_error_rate(reference: str, hypothesis: str) -> float:
    expected = list(reference)
    observed = list(hypothesis)
    return _edit_distance(expected, observed) / max(len(expected), 1)


def _symptom_key(item: dict[str, Any]) -> tuple[str, str, str | None]:
    return (item["english_name"], item["status"], item.get("duration"))


def symptom_scores(gold: list[dict[str, Any]], predicted: list[dict[str, Any]]) -> dict[str, float]:
    expected = {_symptom_key(item) for item in gold}
    observed = {_symptom_key(item) for item in predicted}
    true_positive = len(expected & observed)
    precision = true_positive / max(len(observed), 1)
    recall = true_positive / max(len(expected), 1)
    return {"precision": precision, "recall": recall, "f1": 2 * precision * recall / max(precision + recall, 1e-12)}


def negation_accuracy(gold: list[dict[str, Any]], predicted: list[dict[str, Any]]) -> float:
    expected = {item["english_name"]: item["status"] == "denied" for item in gold}
    observed = {item["english_name"]: item["status"] == "denied" for item in predicted}
    if not expected:
        return 1.0
    return sum(expected.get(name) == observed.get(name, False) for name in expected) / len(expected)


def alert_scores(gold_alerts: list[bool], predicted_alerts: list[bool]) -> dict[str, int | float]:
    pairs = list(zip(gold_alerts, predicted_alerts, strict=False))
    true_positive = sum(expected and observed for expected, observed in pairs)
    false_positive = sum(not expected and observed for expected, observed in pairs)
    false_negative = sum(expected and not observed for expected, observed in pairs)
    precision = true_positive / max(true_positive + false_positive, 1)
    recall = true_positive / max(true_positive + false_negative, 1)
    return {"precision": precision, "recall": recall, "false_alarms": false_positive, "missed_errors": false_negative}


@dataclass
class EvaluationSummary:
    wer: float
    cer: float
    symptom_precision: float
    symptom_recall: float
    symptom_f1: float
    negation_accuracy: float
    disagreement_precision: float
    disagreement_recall: float
    false_alarms: int
    missed_errors: int


def evaluate_records(records: list[dict[str, Any]]) -> EvaluationSummary:
    if not records:
        raise ValueError("At least one evaluation record is required")
    wers = [word_error_rate(item["reference_transcript"], item["predicted_transcript"]) for item in records]
    cers = [character_error_rate(item["reference_transcript"], item["predicted_transcript"]) for item in records]
    symptom = symptom_scores(
        [symptom for item in records for symptom in item.get("gold_symptoms", [])],
        [symptom for item in records for symptom in item.get("predicted_symptoms", [])],
    )
    negation = [negation_accuracy(item.get("gold_symptoms", []), item.get("predicted_symptoms", [])) for item in records]
    alerts = alert_scores(
        [bool(item.get("gold_disagreement")) for item in records],
        [bool(item.get("predicted_disagreement")) for item in records],
    )
    return EvaluationSummary(
        wer=sum(wers) / len(wers), cer=sum(cers) / len(cers),
        symptom_precision=symptom["precision"], symptom_recall=symptom["recall"], symptom_f1=symptom["f1"],
        negation_accuracy=sum(negation) / len(negation), disagreement_precision=alerts["precision"],
        disagreement_recall=alerts["recall"], false_alarms=int(alerts["false_alarms"]), missed_errors=int(alerts["missed_errors"]),
    )
