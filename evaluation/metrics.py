"""Record-local evaluation. Metric definitions and denominators in docs/PHASE4.md."""
from collections import Counter
from dataclasses import dataclass
import re
import unicodedata

from app.nlp import MARATHI_NUMBERS


def normalize_duration(value):
    if value is None:
        return None
    value = unicodedata.normalize("NFC", value).strip()
    if not value:
        raise ValueError("use null for absent duration")
    if value == "आठवडाभरापासून":
        return "P1W"
    units = {"दिवस": "D", "आठवडा": "W", "आठवडे": "W", "महिना": "M",
             "महिने": "M", "तास": "TH", "मिनिटे": "TM", "मिनिट": "TM"}
    match = re.fullmatch(r"(.+?)\s*(" + "|".join(units) + r")(?:ांपासून|पासून)?", value)
    if match:
        number, unit = match.groups()
        number = MARATHI_NUMBERS.get(number, number)
        if number.isdecimal() and int(number) > 0:
            suffix = units[unit]
            return ("PT" if suffix.startswith("T") else "P") + str(int(number)) + suffix[-1]
    return value


def ratio(a, b):
    return a / b if b else None


def clean(text):
    return " ".join(unicodedata.normalize("NFC", text).split())


def edits(reference, hypothesis):
    # Each cell stores distance, substitutions, deletions and insertions.
    previous = [(j, 0, 0, j) for j in range(len(hypothesis) + 1)]
    for i, target in enumerate(reference, 1):
        current = [(i, 0, i, 0)]
        for j, output in enumerate(hypothesis, 1):
            diag, up, left = previous[j-1], previous[j], current[-1]
            if target == output:
                current.append(diag)
            elif diag[0] <= min(up[0], left[0]):
                current.append((diag[0]+1, diag[1]+1, diag[2], diag[3]))
            elif up[0] <= left[0]:
                current.append((up[0]+1, up[1], up[2]+1, up[3]))
            else:
                current.append((left[0]+1, left[1], left[2], left[3]+1))
        previous = current
    return previous[-1]


def speech_scores(rows, words):
    totals = Counter()
    rates = []
    for row in rows:
        ref, hyp = (clean(row[k]) for k in ("reference_transcript", "predicted_transcript"))
        if words:
            ref, hyp = ref.split(), hyp.split()
        n, s, d, i = edits(ref, hyp)
        totals.update(errors=n, substitutions=s, deletions=d, insertions=i, reference_units=len(ref))
        if ref:
            rates.append(n / len(ref))
    return dict(totals, corpus_rate=ratio(totals["errors"], totals["reference_units"]),
                macro_record_rate=ratio(sum(rates), len(rates)), macro_records=len(rates))


def word_error_rate(reference, hypothesis):
    ref = clean(reference).split()
    return ratio(edits(ref, clean(hypothesis).split())[0], len(ref))


def character_error_rate(reference, hypothesis):
    ref = clean(reference)
    return ratio(edits(ref, clean(hypothesis))[0], len(ref))


def mentions(row, field):
    identity = row["recording_id"], row["speaker_id"], row["speaker_role"]
    return Counter((*identity, m["english_name"], m["status"], normalize_duration(m["duration"]))
                   for m in row[field])


def project(items, key):
    result = Counter()
    for mention, count in items.items():
        result[key(mention)] += count
    return result


def prf(tp, gold, pred):
    return dict(tp=tp, fp=pred-tp, fn=gold-tp, precision=ratio(tp, pred),
                recall=ratio(tp, gold), f1=ratio(2*tp, pred+gold))


def symptom_metrics(rows):
    refs, hyps = Counter(), Counter()
    for row in rows:
        refs.update(mentions(row, "gold_symptoms"))
        hyps.update(mentions(row, "predicted_symptoms"))

    def overlap(key):
        return (project(refs, key) & project(hyps, key)).total()

    gold, predicted = refs.total(), hyps.total()
    detected = overlap(lambda m: m[:4])
    exact = (refs & hyps).total()
    status = overlap(lambda m: m[:5])
    polarity = overlap(lambda m: (*m[:4], m[4] == "denied"))
    labels = project(refs, lambda m: m[:5])
    missing = labels - project(hyps, lambda m: m[:5])
    denied = sum(n for k, n in labels.items() if k[4] == "denied")
    missed = sum(n for k, n in missing.items() if k[4] == "denied")

    def durations(items):
        return project(Counter({m: n for m, n in items.items() if m[5] is not None}),
                       lambda m: (*m[:4], m[5]))

    expected, observed = durations(refs), durations(hyps)
    known = expected.total()
    correct = (expected & observed).total()
    paired = (project(expected, lambda m: m[:4]) & project(observed, lambda m: m[:4])).total()
    absent, wrong, extra = known-paired, paired-correct, observed.total()-paired
    return dict(gold=gold, predicted=predicted, detection=prf(detected, gold, predicted),
                exact=prf(exact, gold, predicted), status_correct=status,
                status_wrong_on_detected=detected-status, status_accuracy_on_detected=ratio(status, detected),
                status_accuracy_all_gold=ratio(status, gold), polarity_correct=polarity,
                negation_accuracy=ratio(polarity, gold), gold_denied=denied, missed_negations=missed,
                duration=dict(known=known, correct=correct, missing=absent, wrong=wrong,
                              spurious=extra, accuracy_known=ratio(correct, known)))


def alert_scores(gold_alerts, predicted_alerts):
    pairs = list(zip(gold_alerts, predicted_alerts, strict=True))
    if any(type(v) is not bool for pair in pairs for v in pair):
        raise ValueError("alert decisions must be boolean")
    c = Counter(pairs)
    tp, fp, fn = c[True, True], c[False, True], c[True, False]
    return dict(tp=tp, tn=c[False, False], false_alarms=fp, missed_errors=fn,
                precision=ratio(tp, tp+fp), recall=ratio(tp, tp+fn))


@dataclass
class EvaluationSummary:
    mode: str
    records: int
    symptoms: dict
    words: dict
    characters: dict
    alert_records: int
    reviewer_alerts: dict | None

    @property
    def symptom_precision(self):
        return self.symptoms["detection"]["precision"]

    @property
    def symptom_recall(self):
        return self.symptoms["detection"]["recall"]

    @property
    def symptom_f1(self):
        return self.symptoms["detection"]["f1"]

    @property
    def negation_accuracy(self):
        return self.symptoms["negation_accuracy"]

    @property
    def false_alarms(self):
        return self.reviewer_alerts and self.reviewer_alerts["false_alarms"]


def evaluate_records(records):
    if not records or len({r["recording_id"] for r in records}) != len(records):
        raise ValueError("empty input or duplicate recording ID")
    labels, flags = [], []
    for row in records:
        label, flag = row["gold_disagreement"], row["predicted_disagreement"]
        if label is not None:
            labels.append(label)
            flags.append(flag)
    return EvaluationSummary("audio", len(records), symptom_metrics(records),
                             speech_scores(records, True), speech_scores(records, False),
                             len(labels), alert_scores(labels, flags) if labels else None)


def compare_models(first, second):
    """One shared alert decision per recording, scored against either model's errors."""
    if not first or first.keys() != second.keys():
        raise ValueError("model recording IDs must match exactly")
    flags, errors = [], []
    text_diff = mention_diff = mismatch = shared = both = text_errors = mention_errors = 0
    for rid, a in first.items():
        b = second[rid]
        if any(a[k] != b[k] for k in a if not k.startswith("predicted_")
               and k not in ("model_id", "revision")):
            raise ValueError("inconsistent identity or reference")
        if (a["model_id"], a["revision"]) == (b["model_id"], b["revision"]):
            raise ValueError("two distinct checkpoints required")
        if a["predicted_disagreement"] != b["predicted_disagreement"]:
            raise ValueError("conflicting alert decisions")
        flags.append(a["predicted_disagreement"])
        ref = clean(a["reference_transcript"]), mentions(a, "gold_symptoms")
        x, y = [(clean(r["predicted_transcript"]), mentions(r, "predicted_symptoms")) for r in (a, b)]
        text_diff += x[0] != y[0]
        mention_diff += x[1] != y[1]
        mismatch += x != y
        text_errors += x[0] != ref[0] or y[0] != ref[0]
        mention_errors += x[1] != ref[1] or y[1] != ref[1]
        both += x != ref and y != ref
        shared += x == y and x != ref
        errors.append(x != ref or y != ref)
    return dict(records=len(first), model_mismatches=mismatch, transcript_mismatches=text_diff,
                symptom_mismatches=mention_diff, reference_errors=sum(errors),
                transcript_error_records=text_errors, symptom_error_records=mention_errors,
                both_wrong=both, identical_wrong_outputs=shared, error_alerts=alert_scores(errors, flags))
