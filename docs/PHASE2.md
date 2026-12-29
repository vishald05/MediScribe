# Phase 2 local Marathi checks

The Windows demo stays on its original launcher. Real mode uses Python 3.12, CPU, a separate build and one loopback origin. The server and CLI load cached files offline. Use only authorized fictional recordings.

## Checkpoints

- [Whisper Small](https://huggingface.co/openai/whisper-small) · Apache-2.0, public, 244M parameters. The pinned [generation settings](https://huggingface.co/openai/whisper-small/blob/973afd24965f72e36ca33b3055d56a652f456b4d/generation_config.json) include Marathi token 50320. Pass flat mono float32 PCM at 16 kHz to WhisperProcessor. Generate with WhisperForConditionalGeneration using language `mr` and task `transcribe`. The safetensors file is 966,995,080 bytes.
- [AI4Bharat IndicConformer](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual) · MIT, gated, 600M parameters. [Hub metadata](https://huggingface.co/api/models/ai4bharat/indic-conformer-600m-multilingual?blobs=true) lists a 2,556,502,929-byte snapshot and maps AutoConfig and AutoModel to [model_onnx.py](https://huggingface.co/ai4bharat/indic-conformer-600m-multilingual/blob/2a77d305038dfc502fd9464e7d028b90381976cb/model_onnx.py). No AutoProcessor or AutoModelForCTC mapping is advertised. The documented interface takes mono [1, samples] at 16 kHz. Use `model(wav, "mr", "ctc")` for Marathi text. RNNT is another option.
- Revisions are pinned in `app/models.py`. The reviewed Indic wrapper calls snapshot_download without passing revision or local_files_only. The local adapter therefore opens the pinned cache directly, checks the preprocessor digest, executes the encoder and CTC decoder on CPU, and applies the Marathi mask before greedy decoding. No Hub Python module runs. Review any new revision before allowing it.

## Setup in PowerShell from the project root

Skip environment creation if the real environment already exists. Keep the original demo environment. Install the matched CPU wheels before project requirements. Use one CPU ONNX Runtime distribution. Node dependencies are shared with the demo.

```powershell
py -3.12 -m venv .venv-real
.\.venv-real\Scripts\python.exe -m pip install --disable-pip-version-check --index-url https://download.pytorch.org/whl/cpu torch==2.8.0 torchaudio==2.8.0
.\.venv-real\Scripts\python.exe -m pip install --disable-pip-version-check -r requirements-models.txt
.\.venv-real\Scripts\python.exe -m pip check
.\.venv-real\Scripts\python.exe -m pytest -q
```

Allow about 972 MB for Whisper and 2.50 GB for the Indic CTC assets plus cache overhead. Accept the Indic gate and sign in locally with the Hugging Face CLI first. Never put a token in command arguments.

```powershell
.\.venv-real\Scripts\hf.exe download openai/whisper-small --revision 973afd24965f72e36ca33b3055d56a652f456b4d --include "*.json" "merges.txt" "model.safetensors" --max-workers 1
.\.venv-real\Scripts\hf.exe download ai4bharat/indic-conformer-600m-multilingual --revision 2a77d305038dfc502fd9464e7d028b90381976cb --include "assets/*" --exclude "assets/joint_*" "assets/rnnt_*" --max-workers 1
```

## Acceptance run

Use two different fictional Marathi sentences, one doctor question and one patient response. Keep each WAV at or below 30 seconds. Split longer recordings first. FFmpeg must be on PATH. Run one or both files through the CLI, then start the server.

```powershell
.\start-real.cmd .\doctor.wav
.\start-real.cmd .\doctor.wav .\patient.wav
.\start-real.cmd
```

Each CLI JSON line identifies the clip, model, revision, device, duration, demo flag and result. Latency in milliseconds excludes loading and decoding. Errors, identical decoded inputs and repeated transcripts from the same checkpoint across distinct sentences cause a nonzero exit. CLI runs leave the consultation database untouched.

Open [the UI](http://127.0.0.1:8001). Confirm [health](http://127.0.0.1:8001/health) says `demo_mode=false`. Health does not load weights. Start a consultation, upload one WAV per speaker and process. Reopen and check four cards against the original clips. Only successful processing replaces prior transcripts. Storage is `data/phase2.db` and `data/phase2-audio/`. Stop with Ctrl+C.

Optional Edge automation in a second PowerShell session follows. The full test creates a consultation and retains its WAVs in real-mode storage. The mode check alone exercises no inference.

```powershell
$tools = Join-Path $env:TEMP 'mediscribe-phase2-browser'
npm.cmd install --prefix $tools --no-audit --no-fund --ignore-scripts playwright-core@1.66.1
$env:NODE_PATH = Join-Path $tools 'node_modules'
node tests/phase2.cjs --check-mode
node tests/phase2.cjs .\doctor.wav .\patient.wav
```
