from app.nlp import compare_entries, extract_symptoms


def test_doctor_question_keeps_its_source_role():
    entries = extract_symptoms("तुम्हाला ताप आहे का?", "doctor", "question", "whisper")
    assert [(e.english_name, e.speaker_role, e.source_audio_clip_id) for e in entries] == [
        ("fever", "doctor", "question")
    ]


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


def test_alternate_negative_spelling_stays_in_its_clause():
    entries = extract_symptoms("ताप नहीं पण खोकला आहे", "patient", "clip", "whisper")
    assert {e.english_name: e.status for e in entries} == {"fever": "denied", "cough": "reported"}


def test_comparison_flags_status_missing_and_duration():
    w = extract_symptoms("मला दोन दिवसांपासून ताप आहे", "patient", "c", "whisper")
    i = extract_symptoms("मला ताप नाही", "patient", "c", "indic_conformer")
    disagreements = compare_entries(w, i)
    assert any(d.kind == "contradictory_status" for d in disagreements)
    assert any(d.kind == "different_duration" for d in disagreements)


def test_clip_alignment_and_correction():
    from app.demo import transcript_for
    from app.nlp import merge_review

    def extract(clip, model):
        return extract_symptoms(transcript_for(model), "patient", clip, model)

    draft = extract("a", "whisper") + extract("b", "whisper")
    other = extract("b", "indic_conformer") + extract("a", "indic_conformer")
    flags = compare_entries(draft, other)
    assert len(flags) == 2
    assert all(d.whisper.source_audio_clip_id == d.indic_conformer.source_audio_clip_id for d in flags)
    saved = [dict(draft[0].model_dump(), status="denied")]
    reviewed = merge_review(draft, saved)
    assert reviewed[0].status == "denied"
    assert reviewed[2].status == "reported"
    assert merge_review([], saved) == []
