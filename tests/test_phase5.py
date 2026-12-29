"""Fictional development regressions. API tests supply scripted outputs, never live ASR."""
import pytest
from conftest import signed_client

from app import main
from app.nlp import compare_entries, extract_symptoms, review_entries


def extract(text, clip="a", model="whisper", role="patient"):
    entries = extract_symptoms(text, role, clip, model)
    for e in entries:
        assert text[e.evidence_start:e.evidence_end] == e.marathi_phrase
        assert (e.speaker_role, e.source_audio_clip_id, e.source_model) == (role, clip, model)
    return entries


@pytest.mark.parametrize("text,expected", [
    ("मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.", [("fever","denied",None), ("cough","reported","2 दिवस")]),
    ("मला ताप आहे, पण २ दिवसांपासून खोकला नाही.", [("fever","reported",None), ("cough","denied","2 दिवस")]),
    ("ताप? खोकला नाही। कदाचित चक्कर येते.", [("fever","question",None), ("cough","denied",None), ("dizziness","unclear",None)]),
    ("ताप आणि खोकला नाही.", [("fever","denied",None), ("cough","denied",None)]),
    ("ताप, खोकला आणि सर्दी नाही.", [("fever","denied",None), ("cough","denied",None), ("cold","denied",None)]),
    ("तीन दिवसांपासून ताप आणि खोकला आहे.", [("fever","reported","3 दिवस"), ("cough","reported","3 दिवस")]),
    ("ताप दोन दिवस नाही तीन दिवस आहे.", [("fever","unclear",None)]),
    ("ताप नाही; आजपासून ताप आहे.", [("fever","denied",None), ("fever","reported","आजपासून")]),
    ("फिट आली होती की फक्त चक्कर होती हे माहीत नाही.", [("seizure","unclear",None), ("dizziness","unclear",None)]),
    ("  🙂 ता‍प नाही, FEVER आहे", [("fever","denied",None), ("fever","reported",None)]),
    ("तापमान ठीक आहे.", []),
])
def test_clauses(text, expected):
    entries = extract(text)
    assert [(e.english_name, e.status, e.duration) for e in entries] == expected
    assert len({e.evidence_id for e in entries}) == len(entries)


def test_question_and_reply():
    assert extract("ताप आहे का", "d", role="doctor")[0].status == "question"
    assert extract("मला ताप नाही.", "p")[0].status == "denied"
    assert extract("नाही.", "p") == []
    reply, = review_entries("नाही.", "patient", "p", "whisper")
    assert reply.unresolved_reply and reply.decision == "pending" and reply.status == "unclear"


def test_ordered_alignment_and_isolation():
    a = extract("ताप आहे. ताप नाही.")
    b = extract("ताप नाही.", "a", "indic_conformer")
    flags = compare_entries(a, b)
    assert len(flags) == 1 and flags[0].whisper == a[0] and flags[0].indic_conformer is None
    other = extract("ताप नाही.", "b")
    assert not compare_entries([a[0], *other], extract("ताप नाही.", "b", "indic_conformer") +
                               extract("ताप आहे.", "a", "indic_conformer"))
    for mismatch in [other, extract("ताप नाही.", role="doctor")]:
        assert [f.kind for f in compare_entries([a[0]], mismatch)] == ["missing_symptom"]*2
    c = extract("ताप आहे. कदाचित दोन दिवसांपासून ताप आहे.", "a", "indic_conformer")
    flags = compare_entries(a, c)
    assert {f.kind for f in flags} == {"contradictory_status", "different_duration", "unclear"}
    assert all(f.whisper == a[1] and f.indic_conformer == c[1] for f in flags)


@pytest.fixture
def demo(monkeypatch):
    with signed_client(main.app) as client:
        base = "/consultations/" + client.post("/demo/consultation").json()["id"]
        def process(w, i):
            monkeypatch.setattr(main, "transcript_for", lambda name: w if name == "whisper" else i)
            return client.post(base + "/process", headers={"X-Revision": str(client.get(base + "/notes").json()["revision"])}).json()
        def save(notes, approved=False):
            current = client.get(base + "/notes").json()
            return client.put(base + "/notes/review", json=dict(notes=notes, approved=approved,
                run_id=current["run_id"], revision=current["revision"],
                resolved=[f["flag_id"] for f in current["disagreements"]]))
        yield process, save, lambda: client.get(base + "/notes").json()


def test_review_multiple_and_indic_only(demo):
    process, save, reopen = demo
    text = "ताप आहे. ताप नाही."
    result = process(text, text + " खोकला आहे.")
    rows = result["notes"]
    first, second, only = rows
    assert only["source_model"] == "indic_conformer" and only["decision"] == "pending"
    assert save(rows, True).status_code == 422
    first["decision"] = "rejected"
    second.update(status="unclear", duration="1 दिवस")
    only["decision"] = "draft"
    assert save(rows, True).is_success
    assert reopen()["notes"] == rows and reopen()["approved"]
    assert reopen()["evidence"] == result["evidence"]
    process(text, text + " खोकला आहे.")
    assert reopen()["notes"] == rows and not reopen()["approved"]
    assert save(rows[1:]).status_code == 422
    assert save(rows + [first]).status_code == 422
    assert save([dict(first, marathi_phrase="changed"), second, only]).status_code == 422
    process("ताप आहे.", "ताप आहे.")
    assert reopen()["notes"][0]["decision"] == "draft"
    assert save(rows).status_code == 422


def test_agreement_can_be_wrong_and_reviewer_can_add(demo):
    process, save, reopen = demo
    # Fictional reference is fever denied and cough present. Both scripted models miss both facts.
    result = process("ताप आहे.", "ताप आहे.")
    assert not result["disagreements"] and not reopen()["approved"]
    fever, = result["notes"]
    fever["status"] = "denied"
    manual = dict(fever, english_name="cough", marathi_phrase="खोकला", source_model="reviewer",
                  evidence_id="reviewer-one", evidence_start=None, evidence_end=None, status="reported")
    for change in [dict(source_audio_clip_id="other"), dict(speaker_role="doctor"), dict(evidence_start=0)]:
        assert save([fever, dict(manual, **change)]).status_code == 422
    assert save([fever, manual], True).is_success
    assert reopen()["notes"] == [fever, manual]
    assert [e["status"] for e in reopen()["evidence"]] == ["reported","reported"]
    process("ताप आहे.", "ताप आहे.")
    assert reopen()["notes"] == [fever, manual]


def test_pending_cannot_be_approved_as_fact(demo):
    process, save, reopen = demo
    reply, = process("नाही", "नाही")["notes"]
    assert save([reply]).is_success and reopen()["notes"] == [reply]
    assert save([reply], True).status_code == 422
    assert save([dict(reply, decision="draft", status="reported")], True).status_code == 422
    assert save([dict(reply, decision="rejected")], True).status_code == 422  # empty patient note
