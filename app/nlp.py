"""Conservative Marathi symptom extraction. It reports mentions only; it never diagnoses."""

from dataclasses import dataclass
from hashlib import sha256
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

ALIASES = {
    "fever": ("fever",), "cough": ("cough", "खोकल्याचा", "खोकल्यामुळे"),
    "headache": ("headache", "डोकं दुखतंय"), "breathlessness": ("दम लागतो", "दम लागतोय"),
    "cold": ("नाक वाहतंय", "नाक वाहत"), "sore throat": ("sore throat",),
    "rash": ("rash",), "weakness": ("weakness",), "loss of appetite": ("भूक कमी लागते",),
    "back pain": ("कंबर दुखत",), "vomiting": ("उल्टी",),
}
NAMES = {phrase.lower(): s.english for s in SYMPTOMS for phrase in (*s.phrases, *ALIASES.get(s.english, ()))}
# Python's \b splits Devanagari base letters from their combining marks.
LEFT = r"(?<![\w\u0900-\u0963])"
RIGHT = r"(?![\w\u0900-\u0963])"
PHRASE = re.compile(LEFT + "(?:" + "|".join(map(re.escape, sorted(NAMES, key=len, reverse=True))) +
                    r")(?=(?:ही|च|त|ते|तो|तं|ंय|ं|ा|ी|ने|ाचा|ातून|ला|ामुळे|य)?" + RIGHT + ")", re.I)
NEGATIVE = re.compile(LEFT + r"(?:नाही[तच]?|नाहीये|नाहीय|नाहीयेत|नहीं|नसते|नसतो|नसती|नव्हता|नव्हती|नव्हते|नको|नाहीसा|no|without)" + RIGHT, re.I)
UNCERTAIN = re.compile(r"कदाचित|बहुतेक|वाटतं|वाटते|शक्यता|असू शक|असेल|(?:खात्री|माहीत|माहित|कळत|नक्की) नाही|maybe|perhaps", re.I)
QUESTION = re.compile(LEFT + r"(?:का|कधी|किती|कुठे|कसा|कशी|काय|केव्हा)" + RIGHT)
BREAK = re.compile(r"[,;:।॥.!?？\n]+|" + LEFT + r"(?:मात्र|परंतु|तरी|आणि|किंवा|पण(?!\s+(?:नाही|आहे))|but|and)" + RIGHT, re.I)
MARATHI_NUMBERS = {"एक": "1", "दोन": "2", "तीन": "3", "चार": "4", "पाच": "5", "सहा": "6", "सात": "7", "आठ": "8", "नऊ": "9", "दहा": "10"}
DURATION = re.compile(LEFT + r"(\d+|" + "|".join(MARATHI_NUMBERS) +
                      r")\s*(दिवस|आठवडे|आठवडा|महिने|महिना|तास|मिनिटे)(?:ांपासून|पासून)?|कालपासून|आजपासून|आठवडाभरापासून")


def normalize_marathi(text: str) -> str:
    return unicodedata.normalize("NFC", text).replace("\u200d", "").strip()


def _duration(context):
    match = DURATION.search(context)
    if not match:
        return None
    if not match[1]:
        return "1 आठवडा" if match[0] == "आठवडाभरापासून" else match[0]
    number = MARATHI_NUMBERS.get(match[1], match[1])
    return f"{int(number)} {match[2]}"


def _clauses(text):
    start = 0
    for boundary in BREAK.finditer(text):
        yield start, boundary.start(), boundary.group()
        start = boundary.end()
    yield start, len(text), ""


def _entry(text, role, clip, model, start, end, name, status, duration=None, reply=False):
    identity = repr((clip, role, model, text, start, end, name))
    return SymptomEntry(english_name=name, marathi_phrase=text[start:end], status=status,
                        duration=duration, speaker_role=role, source_audio_clip_id=clip, source_model=model,
                        evidence_id=sha256(identity.encode()).hexdigest(), evidence_start=start, evidence_end=end,
                        unresolved_reply=reply, decision="pending" if reply else "draft")


def extract_symptoms(text: str, speaker_role: str, clip_id: str, source_model: str) -> list[SymptomEntry]:
    # Track original code-point positions through removal of invisible joiners.
    positions = [i for i, char in enumerate(text) if char not in "\u200d\u200c"]
    clean = "".join(text[i] for i in positions)
    clauses = list(_clauses(clean))
    entries = []
    inherited_duration = None
    for index, (left, right, separator) in enumerate(clauses):
        prefix_duration, inherited_duration = inherited_duration, None
        clause = clean[left:right]
        matches = list(PHRASE.finditer(clause))
        if not matches:
            continue
        question = "?" in separator or "？" in separator or (
            speaker_role == "doctor" and QUESTION.search(clause))
        # A trailing predicate can cover a bare coordinated list, e.g. ताप आणि खोकला नाही.
        shared = ""
        stop = separator
        cursor = index
        while stop.lower() in ("आणि", "किंवा", ",", "and") and not clause[matches[-1].end():].strip():
            cursor += 1
            a, b, stop = clauses[cursor]
            following = clean[a:b].strip()
            next_symptom = PHRASE.match(following)
            if not next_symptom or DURATION.search(following):
                break
            if cursor == index+1 and len(matches) == 1 and separator != "किंवा":
                inherited_duration = _duration(clause[:matches[0].start()]) or prefix_duration
            shared = following[next_symptom.end():]
            question = question or "?" in stop or (speaker_role == "doctor" and QUESTION.search(shared))
            if shared.strip():
                break
        for n, match in enumerate(matches):
            start, end = left + match.start(), left + match.end()
            # Exclude negation intrinsic to a phrase such as भूक लागत नाही.
            before = clause[:match.start()] if n == 0 else ""
            after = clause[match.end():matches[n+1].start()] if n+1 < len(matches) else clause[match.end():] + shared
            context = before + " " + after
            durations = list(DURATION.finditer(context))
            duration = _duration(context) or (prefix_duration if n == 0 else None)
            if len(durations) > 1:
                # A negator between durations can correct the number rather than deny the finding.
                duration = None
            if question:
                status = "question"
            elif len(durations) > 1 or UNCERTAIN.search(context) or (
                    len(matches) > 1 and " की " in clause and UNCERTAIN.search(clause)):
                status = "unclear"
            elif NEGATIVE.search(context):
                status = "denied"
            else:
                status = "reported"
            entries.append(_entry(text, speaker_role, clip_id, source_model, positions[start], positions[end-1]+1,
                                  NAMES[match.group().lower()], status, duration))
    return entries


def review_entries(text, role, clip, model):
    entries = extract_symptoms(text, role, clip, model)
    if role == "patient" and not entries and re.fullmatch(
            r"(?:(?:होय|हो|नाहीये|नाही|नको|आहे|बहुतेक|माहीत नाही|डॉक्टर|yes|no)[\s,.!?।]*)+",
            text.strip(), re.I):
        return [_entry(text, role, clip, model, 0, len(text), "Unresolved reply", "unclear", reply=True)]
    return entries


def _align(left, right):
    """Keep occurrence order. For unequal counts prefer matching status and duration."""
    if len(left) == len(right):
        yield from zip(left, right)
        return
    if len(left) < len(right):
        for b, a in _align(right, left):
            yield a, b
        return
    # Minimum-cost ordered subsequence of the longer list. Gaps represent omissions.
    costs = [[0]*(len(right)+1) for _ in range(len(left)+1)]
    for i in range(len(left)-1, -1, -1):
        for j in range(len(right)-1, -1, -1):
            if len(left)-i < len(right)-j:
                continue
            a, b = left[i], right[j]
            pair = costs[i+1][j+1] + 2*(a.status != b.status) + (a.duration != b.duration)
            costs[i][j] = pair if len(left)-i == len(right)-j else min(pair, costs[i+1][j])
    j = 0
    for i, a in enumerate(left):
        if j == len(right):
            yield a, None
            continue
        b = right[j]
        if costs[i][j] == costs[i+1][j+1] + 2*(a.status != b.status) + (a.duration != b.duration):
            yield a, b
            j += 1
        else:
            yield a, None


def compare_entries(whisper: list[SymptomEntry], indic: list[SymptomEntry]) -> list[Disagreement]:
    groups = {}
    for side, entries in enumerate((whisper, indic)):
        for entry in entries:
            key = (entry.source_audio_clip_id, entry.speaker_role, entry.english_name)
            groups.setdefault(key, ([], []))[side].append(entry)
    result = []
    for (_, _, name), pair in groups.items():
        for w, i in _align(*pair):
            flags = {}
            if not w or not i:
                flags["missing_symptom"] = ("IndicConformer" if w else "Whisper") + " missed this mention."
            else:
                if w.status != i.status:
                    flags["contradictory_status"] = "The models disagree on the status."
                if w.duration != i.duration:
                    flags["different_duration"] = "The models give different durations."
            if any(e and e.status == "unclear" for e in (w, i)):
                flags["unclear"] = "Check the context before interpreting this mention."
            result.extend(Disagreement(english_name=name, kind=k, whisper=w, indic_conformer=i, message=v)
                          for k, v in flags.items())
    return result


def review_draft(whisper, flags):
    return whisper + [f.indic_conformer.model_copy(update={"decision": "pending"})
                      for f in flags if f.kind == "missing_symptom" and f.whisper is None]


def merge_review(draft, saved, roles=None):
    edits = {item["evidence_id"]: item for item in saved if item.get("evidence_id")}
    legacy_items = [item for item in saved if not item.get("evidence_id")]
    result = []
    for entry in draft:
        edit = edits.get(entry.evidence_id)
        if not edit and legacy_items:
            # Old saves have no spans. Never broadcast one edit across repeated mentions.
            def same(item):
                return all(item.get(k) == getattr(entry, k) for k in
                           ("source_audio_clip_id", "source_model", "speaker_role", "english_name", "marathi_phrase"))
            legacy = [item for item in legacy_items if same(item)]
            if len(legacy) == 1 and sum(same(e.model_dump()) for e in draft) == 1:
                edit = legacy[0]
        if edit:
            entry = entry.model_copy(update={k: edit[k] for k in ("status", "duration", "decision") if k in edit})
        result.append(entry)
    for item in saved:
        if (item.get("source_model") == "reviewer" and roles
                and roles.get(item["source_audio_clip_id"]) == item["speaker_role"]):
            result.append(SymptomEntry.model_validate(item))
    return result


def validate_review(notes, draft, roles, approved):
    originals = {e.evidence_id: e for e in draft}
    seen = set()
    for entry in notes:
        if not entry.evidence_id or entry.evidence_id in seen:
            raise ValueError("Missing or duplicate evidence ID.")
        seen.add(entry.evidence_id)
        if entry.source_model == "reviewer":
            if (roles.get(entry.source_audio_clip_id) != entry.speaker_role
                    or entry.english_name not in {s.english for s in SYMPTOMS}
                    or not entry.marathi_phrase.strip() or entry.unresolved_reply
                    or entry.evidence_start is not None or entry.evidence_end is not None
                    or not entry.evidence_id.startswith("reviewer-")):
                raise ValueError("Reviewer additions require a valid source clip, symptom and phrase.")
        else:
            original = originals.get(entry.evidence_id)
            editable = {"status", "duration", "decision"}
            if not original or entry.model_dump(exclude=editable) != original.model_dump(exclude=editable):
                raise ValueError("Source evidence changed. Reopen this consultation.")
        if entry.unresolved_reply and (entry.decision == "draft" or entry.status != "unclear"):
            raise ValueError("A short reply cannot establish a symptom.")
        if approved and entry.decision == "pending":
            raise ValueError("Resolve pending findings before approval.")
    if not originals.keys() <= seen:
        raise ValueError("Keep all source findings. Use Reject to exclude a finding.")
