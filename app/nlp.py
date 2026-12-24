"""Conservative Marathi symptom extraction. It reports mentions only; it never diagnoses."""

from dataclasses import dataclass
import re
import unicodedata

from .schemas import Disagreement, SymptomEntry


@dataclass(frozen=True)
class Symptom:
    english: str
    phrases: tuple[str, ...]


SYMPTOMS = (
    Symptom("fever", ("ताप",)), Symptom("cough", ("खोकला", "खोकली")),
    Symptom("headache", ("डोकेदुखी", "डोकं दुखत")), Symptom("chest pain", ("छातीत दुखणे", "छातीत दुखत", "छाती दुख")),
    Symptom("abdominal pain", ("पोटदुखी", "पोटात दुखत", "पोट दुख")), Symptom("vomiting", ("उलटी", "ओकारी")),
    Symptom("fatigue", ("थकवा", "थकवा जाणव")), Symptom("breathlessness", ("दम लागणे", "श्वास घेण्यास त्रास", "धाप")),
    Symptom("dizziness", ("चक्कर", "गरगर")), Symptom("cold", ("सर्दी", "नाक वाहणे")),
    Symptom("sore throat", ("घसा दुखणे", "घसा दुखत")), Symptom("diarrhea", ("जुलाब",)),
    Symptom("constipation", ("बद्धकोष्ठता", "शौचास त्रास")), Symptom("body ache", ("अंगदुखी", "अंग दुख")),
    Symptom("rash", ("पुरळ", "खाज")), Symptom("weakness", ("अशक्तपणा", "अशक्त")),
    Symptom("loss of appetite", ("भूक न लागणे", "भूक लागत नाही")), Symptom("swelling", ("सूज",)),
    Symptom("palpitations", ("हृदय जोरात धडधड", "धडधड")), Symptom("seizure", ("आकडी", "फिट")),
    Symptom("sleep difficulty", ("झोप न येणे", "झोप येत नाही")), Symptom("nausea", ("मळमळ",)),
    Symptom("back pain", ("कंबरदुखी", "कंबरेत दुख")), Symptom("joint pain", ("सांधेदुखी", "सांधे दुख")),
)

NEGATIONS = ("नाही", "नसते", "नसतो", "नसती", "नव्हता", "नव्हती", "नव्हते", "नको")
UNCERTAINTY = ("कदाचित", "बहुतेक", "वाटतं", "वाटते", "शक्यता", "असू शकतो", "असू शकते")
CONJUNCTIONS = ("पण", "मात्र", "परंतु", "तरी", "आणि")
DURATION_RE = re.compile(r"(?:(\d+|एक|दोन|तीन|चार|पाच|सहा|सात|आठ|नऊ|दहा)\s*(दिवस|आठवडे|आठवडा|महिने|महिना|तास)(?:ांपासून|पासून)?|कालपासून|आजपासून)")
MARATHI_NUMBERS = {"एक": "1", "दोन": "2", "तीन": "3", "चार": "4", "पाच": "5", "सहा": "6", "सात": "7", "आठ": "8", "नऊ": "9", "दहा": "10"}


def normalize_marathi(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\u200d", "").strip()


def _status(text: str, start: int, end: int) -> str:
    before = text[max(0, start - 35):start]
    after = text[end:min(len(text), end + 35)]
    # A conjunction after a symptom closes its context. This prevents "ताप नाही, पण
    # खोकला आहे" from applying नाही to cough, while retaining it for fever.
    previous_boundaries = [(before.rfind(conjunction), len(conjunction)) for conjunction in CONJUNCTIONS if before.rfind(conjunction) >= 0]
    if previous_boundaries:
        position, length = max(previous_boundaries)
        before = before[position + length:]
    next_boundaries = [after.find(conjunction) for conjunction in CONJUNCTIONS if after.find(conjunction) >= 0]
    if next_boundaries:
        after = after[:min(next_boundaries)]
    local = before + after
    if any(x in local for x in UNCERTAINTY):
        return "unclear"
    if any(x in local for x in NEGATIONS):
        return "denied"
    return "reported"


def _duration(text: str, start: int, end: int) -> str | None:
    before = text[max(0, start - 45):start]
    after = text[end:min(len(text), end + 45)]
    # Duration belongs to the same clause as the symptom; do not borrow the
    # next clause's duration across पण/मात्र/परंतु.
    last_boundary = max((before.rfind(c) for c in CONJUNCTIONS), default=-1)
    if last_boundary >= 0:
        before = before[last_boundary + 1:]
    boundaries = [after.find(c) for c in CONJUNCTIONS if after.find(c) >= 0]
    if boundaries:
        after = after[:min(boundaries)]
    segment = before + after
    match = DURATION_RE.search(segment)
    if not match:
        return None
    if match.group(1):
        number = MARATHI_NUMBERS.get(match.group(1), match.group(1))
        return f"{number} {match.group(2)}"
    return match.group(0)


def extract_symptoms(text: str, speaker_role: str, clip_id: str, source_model: str) -> list[SymptomEntry]:
    text = normalize_marathi(text)
    entries: list[SymptomEntry] = []
    for symptom in SYMPTOMS:
        for phrase in symptom.phrases:
            for match in re.finditer(re.escape(phrase), text):
                entries.append(SymptomEntry(
                    english_name=symptom.english, marathi_phrase=match.group(0),
                    status=_status(text, match.start(), match.end()),
                    duration=_duration(text, match.start(), match.end()),
                    speaker_role=speaker_role, source_audio_clip_id=clip_id, source_model=source_model,
                ))
                break
            else:
                continue
            break
    return entries


def compare_entries(whisper: list[SymptomEntry], indic: list[SymptomEntry]) -> list[Disagreement]:
    result = []
    names = sorted({e.english_name for e in whisper + indic})
    for name in names:
        w = next((e for e in whisper if e.english_name == name), None)
        i = next((e for e in indic if e.english_name == name), None)
        if w and i and w.status != i.status:
            result.append(Disagreement(english_name=name, kind="contradictory_status", whisper=w, indic_conformer=i, message="Models disagree on symptom status; doctor review required."))
        if w and i and w.duration != i.duration:
            result.append(Disagreement(english_name=name, kind="different_duration", whisper=w, indic_conformer=i, message="Models extracted different durations; doctor review required."))
        if w and not i:
            result.append(Disagreement(english_name=name, kind="missing_symptom", whisper=w, message="IndicConformer did not extract a symptom found by Whisper."))
        elif i and not w:
            result.append(Disagreement(english_name=name, kind="missing_symptom", indic_conformer=i, message="Whisper did not extract a symptom found by IndicConformer."))
        if (w and w.status == "unclear") or (i and i.status == "unclear"):
            result.append(Disagreement(english_name=name, kind="unclear", whisper=w, indic_conformer=i, message="At least one model produced an ambiguous symptom status."))
    return result
