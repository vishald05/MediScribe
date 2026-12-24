from app.nlp import compare_entries, extract_symptoms


def test_negation_does_not_leak_across_but():
    text = "मला ताप नाही, पण दोन दिवसांपासून खोकला आहे."
    entries = extract_symptoms(text, "patient", "clip-1", "whisper")
    found = {x.english_name: x for x in entries}
    assert found["fever"].status == "denied"
    assert found["cough"].status == "reported"
    assert found["cough"].duration == "2 दिवस"


def test_unclear_and_unicode_normalization():
    entries = extract_symptoms("बहुतेक मला चक्कर येते", "patient", "c", "whisper")
    assert entries[0].status == "unclear"


def test_comparison_flags_status_missing_and_duration():
    w = extract_symptoms("मला दोन दिवसांपासून ताप आहे", "patient", "c", "whisper")
    i = extract_symptoms("मला ताप नाही", "patient", "c", "indic_conformer")
    disagreements = compare_entries(w, i)
    assert any(d.kind == "contradictory_status" for d in disagreements)
    assert any(d.kind == "different_duration" for d in disagreements)
