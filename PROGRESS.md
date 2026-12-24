# MediScribe-MR progress

Updated: 2026-12-24

## Completed modules

- FastAPI application with SQLite consultation, clip, inference and review persistence.
- Environment configuration, CPU/GPU selection, lazy checkpoint loading and CORS configuration.
- Upload support for common browser audio extensions, MIME checks, size limits, UUID storage and FFmpeg fallback decoding.
- Separate doctor/patient clips, exact source playback endpoint and clip deletion endpoint.
- Whisper Small and AI4Bharat IndicConformer adapter implementations.
- Marathi symptom dictionary/rule engine with reported, denied and unclear statuses, duration extraction and clause-scoped negation.
- Model comparison flags for contradictory status, missing symptoms, differing duration and uncertainty.
- Responsive React/Vite review interface with recording, upload, processing, transcript comparison, source replay, editable notes, approval and print/PDF.
- Explicit deterministic demo consultation, clearly marked as fictional and non-inference.
- 30-record provisional Marathi NLP dataset and evaluation utilities for WER, CER, symptom P/R/F1, negation accuracy, disagreement alert P/R, false alarms and missed errors.
- Architecture, API and setup documentation.

## Actual validation evidence

- `python -m compileall -q app tests evaluation`: passed in the current environment.
- `python -m pytest -q`: passed, 4 tests.
- Live in-process FastAPI workflow passed: consultation creation, WAV multipart upload, clip listing, source streaming, demo dual processing, contradiction detection, review approval, approved dashboard status, clip deletion and post-delete 404.
- Real Uvicorn process passed `GET /health` over HTTP and reported `demo_mode: true`, CPU device and both model loaders unavailable by design in demo mode.
- Focused NLP smoke checks previously passed for `मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.`: fever denied, cough reported, cough duration `दोन दिवस`.
- Workspace diagnostics reported no TypeScript errors for the React app before this backend/evaluation pass.
- Frontend build/server and rendered-browser inspection could not run because `node` and `npm` are not installed in the current environment.

## Verified model functionality

Not verified in this environment. The implementation is present, but model inference was not executed because Transformers, PyTorch, torchaudio and model weights are unavailable. No WER, CER, benchmark or clinical accuracy result is claimed.

## Outstanding blockers

1. Install Python dependencies and Node.js/npm in a network-enabled development environment.
2. Download authorized Whisper Small and AI4Bharat IndicConformer checkpoints.
3. Provide an authorized, de-identified Marathi audio corpus and validate FFmpeg decoding for its codecs.
4. Add authentication, authorization, encryption, retention controls and audit logging before any real patient data.
5. Run browser-level integration tests with a real FastAPI process and record the actual model/hardware environment.

## Remaining features

- Research-grade speaker diarization and timestamped word/clip alignment.
- Stronger Marathi morphology, code-mixing normalization and fluent-speaker adjudication.
- Persistent note versioning and a formal reviewer identity.
- Automated browser/API integration suite and CI dependency matrix.

## Dataset and evaluation plan

`evaluation/provisional_marathi_dataset.jsonl` is fictional and provisional. A fluent Marathi speaker and clinical domain reviewer must validate every annotation before research use. The evaluation script consumes gold/prediction JSONL records and prints metrics, but this repository intentionally contains no fabricated predictions or experimental results. Future evaluation should freeze an unseen test split, record exact model revisions/device/configuration, calculate confidence intervals and separately audit negation false alarms and missed errors.
