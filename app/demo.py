DEMO_TRANSCRIPT = "मला ताप नाही, पण दोन दिवसांपासून खोकला आहे."
DEMO_WHISPER_TRANSCRIPT = "मला ताप आहे, पण दोन दिवसांपासून खोकला आहे."


def transcript_for(model: str) -> str:
    # Deliberately deterministic fictional fixtures, never model results. The
    # Whisper fixture intentionally misses the negation to exercise review UI.
    return DEMO_TRANSCRIPT if model == "indic_conformer" else DEMO_WHISPER_TRANSCRIPT
