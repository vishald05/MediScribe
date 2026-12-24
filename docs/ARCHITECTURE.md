# MediScribe-MR architecture

## Runtime flow

```text
Browser MediaRecorder / upload
        │  doctor or patient clip
        ▼
FastAPI upload validation ──► private data/audio/<uuid>.<ext>
        │
        ├─ demo mode: deterministic fictional transcripts
        └─ model mode: FFmpeg/PCM → 16 kHz mono → Whisper Small
                                  └──────────────→ IndicConformer
        │
        ▼
Marathi NLP dictionary + clause-scoped negation/duration rules
        │
        ▼
Whisper draft + model comparison + disagreement alerts
        │
        ▼
React review workspace → edited notes → explicit reviewer approval → print/PDF
```

## Directory structure

- `app/config.py`: environment configuration and device resolution.
- `app/main.py`: REST endpoints, upload policy, media streaming and deletion.
- `app/db.py`: SQLite SQLAlchemy models for consultations, clips, inferences and reviews.
- `app/models.py`: lazy cached Whisper and IndicConformer adapters.
- `app/nlp.py`: Unicode normalization, symptom dictionary, conservative contextual rules and comparison.
- `src/`: Vite React client, API client, responsive components and styles.
- `evaluation/`: dependency-light WER/CER and clinical extraction metrics.
- `evaluation/provisional_marathi_dataset.jsonl`: 30 fictional provisional annotations.
- `tests/`: backend unit/API tests; run after installing requirements.

## Inference pipeline

The same stored clip is passed independently to both adapters. Each adapter decodes to mono 16 kHz PCM. Whisper uses `WhisperProcessor` and Marathi transcription decoder prompts. IndicConformer uses the Hugging Face `AutoProcessor` and `AutoModelForCTC` with `trust_remote_code=True`. Models are lazy-loaded and cached on first inference. `MEDISCRIBE_DEVICE=auto` selects CUDA only when PyTorch reports it available.

`MEDISCRIBE_DEMO_MODE=true` bypasses checkpoints and returns clearly labelled fictional fixtures. It exists for frontend and API integration testing only.

## NLP rules

The first prototype recognizes 24 common symptoms. It preserves original Marathi matches, maps them to English, extracts simple explicit durations, and detects `नाही`/related negators and uncertainty terms. Context is bounded by conjunctions such as `पण`, so `ताप नाही, पण खोकला आहे` does not transfer fever negation to cough. The engine reports only explicit mentions; it does not infer diagnoses, causes or unmentioned symptoms.

## Privacy and access

Uploads use UUID filenames and are served only through an exact clip-id endpoint, with no directory listing. Audio content is never included in normal logs. The delete endpoint removes the database row and a file only when it is directly inside the configured audio directory. This is a research prototype, not a PHI-compliant deployment: authentication, authorization, encryption at rest and audit logging remain required.
