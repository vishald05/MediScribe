# MediScribe-MR

MediScribe-MR is a research prototype backend that transcribes Marathi doctor/patient audio with Whisper Small and AI4Bharat IndicConformer, extracts explicitly mentioned symptoms into English notes, and flags model disagreements for review. It does **not** diagnose or recommend treatment.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

For real checkpoint inference, install the optional model stack separately. Choose the PyTorch wheel appropriate for the host; the command below illustrates a CPU installation and avoids an accidental CUDA download:

```bash
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
pip install transformers
```

Alternatively, `pip install -r requirements-models.txt` installs the generic PyPI model extra; verify its PyTorch/CUDA footprint before using it on a constrained machine.

FFmpeg must be installed and available on `PATH` for browser formats (WebM/MP3/etc.). The adapters decode audio through FFmpeg when `soundfile` cannot handle a container and resample to identical 16 kHz mono PCM before either model receives it.

## Run

```bash
uvicorn app.main:app --reload
pytest -q
```

OpenAPI is available at `http://127.0.0.1:8000/docs`.

## Frontend

The responsive React/Vite client lives in `src/` and uses the real FastAPI routes. Start the backend first, then run:

```bash
npm install
npm run dev
```

The Vite client runs at `http://127.0.0.1:5173`. Set `VITE_API_URL` if the backend is hosted elsewhere, for example:

```bash
VITE_API_URL=http://127.0.0.1:8000 npm run dev
```

The dashboard supports new consultations, recent consultation status, browser recording, multiple doctor/patient turns, upload, model processing, side-by-side transcripts, source replay, editable notes, disagreement review, explicit approval, and browser print / Save as PDF. The **Open demo fixture** button calls `POST /demo/consultation`; the backend fixture contains the fictional Marathi sentence `मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.` and intentionally gives Whisper a negation-missed draft while IndicConformer preserves the negation. The UI labels this as a demonstration fixture, not a measured model result.

### Demonstration mode

`MEDISCRIBE_DEMO_MODE=true` (the default) uses a deterministic, fictional Marathi fixture: `मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.` It is clearly returned with `is_demo: true` and is not model inference. Set it to `false` to lazily download and load both configured checkpoints. This can require substantial disk, RAM/VRAM, model access and a compatible PyTorch/Transformers installation.

## API examples

```bash
curl -X POST localhost:8000/consultations -H 'content-type: application/json' -d '{"title":"Fictional demo"}'
curl -X POST 'localhost:8000/consultations/CONSULTATION_ID/clips?speaker_role=patient' -F 'audio=@sample.webm'
curl -X POST localhost:8000/consultations/CONSULTATION_ID/process
curl localhost:8000/consultations/CONSULTATION_ID/notes
```

Example process response (demo):

```json
{"consultation_id":"...","transcripts":[{"model":"whisper","transcript":"मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.","is_demo":true}],"notes":[{"english_name":"fever","marathi_phrase":"ताप","status":"denied"},{"english_name":"cough","marathi_phrase":"खोकला","status":"reported","duration":"2 दिवस"}],"disagreements":[]}
```

## Architecture and safety

`app/models.py` contains lazy, cached official Transformers adapters. `app/nlp.py` is a conservative Unicode-aware dictionary/rule engine. SQLite stores consultations, clips, inference transcripts and reviewed notes. Doctor and patient clips are uploaded separately and every note retains its source clip and model. The Whisper draft is preserved; disagreements are never resolved automatically.

The prototype does not include authentication, encryption, production PHI controls, diarization, automatic diagnosis, prescription generation, medical validation, or benchmark claims. Do not upload real patient information.
