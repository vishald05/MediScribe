# Windows setup and troubleshooting

## Fresh workstation

Use a short local folder. Run commands in PowerShell from the folder containing `verify.py`. Use Windows x64, Python 3.12–3.14, Node 24, npm, FFmpeg and Microsoft Edge. The demo needs no model weights, accounts with external providers or tokens. Keep existing environments and private .env files intact.

~~~powershell
python --version
node --version
npm.cmd --version
ffmpeg -version
python -B verify.py
~~~

The verifier creates its own temporary venv and clean source copy, installs binary wheels from requirements.txt, runs pip check, npm ci, the production build, pytest, a demo benchmark and Edge, then cleans its copy. Stop any existing local servers on ports 5173 and 8000 before verification. For cached installation see [Phase 8](PHASE8.md). Check for `Clean verification passed.`

For interactive use run `.\start-demo.cmd`. It creates .env from .env.example only if absent, creates .venv if needed, runs pip and npm install, local account setup, pytest, the build and the launcher. Login requires a 3–32 character lowercase alias using letters, digits, underscores or hyphens and a private 14–256 character passphrase. Use a fresh profile without sync. Do not send credentials to anyone. See [accounts and grants](PHASE7.md).

| Launcher settings | Demo | Real inference |
|---|---|---|
| MEDISCRIBE_DEMO_MODE | true | false |
| MEDISCRIBE_DATABASE_URL | sqlite:///./data/phase1.db | sqlite:///./data/phase2.db |
| MEDISCRIBE_STORAGE_DIR | ./data/phase1-audio | ./data/phase2-audio |
| MEDISCRIBE_DEVICE | cpu | cpu |
| Browser at 127.0.0.1 | 5173 | 8001 |
| VITE_API_URL | http://127.0.0.1:8000 | http://127.0.0.1:8001 |

Keep `MEDISCRIBE_CORS_ORIGINS` on loopback using the matching browser origin. The upload cap defaults to 12 MiB, configurable from 1 to 12 via `MEDISCRIBE_MAX_UPLOAD_MB`. Only public loopback configuration belongs in VITE variables. Do not override pinned checkpoint IDs. Start each mode in a fresh terminal and use Ctrl+C to stop.

## Real inference

Optional and separate. Use Python 3.12 x64, authorized access to both checkpoints, sufficient local cache space and the [pinned CPU setup and model download commands](PHASE2.md#setup-in-powershell-from-the-project-root). Provision .venv-real once. If starting with a clean frontend run `npm.cmd ci --no-audit --no-fund` there first, from the project root. Avoid running ci over an existing working installation. The real launcher expects frontend dependencies already installed.

1. Prepare two different short authorized fictional Marathi WAV files under ignored `data`. No recordings ship with the project.
2. Run `.\start-real.cmd .\data\doctor.wav .\data\patient.wav`. Expect two distinct checkpoints per clip, nonempty transcripts, revisions, CPU latency and `is_demo=false`. The CLI prints transcripts locally. Keep its output private.
3. Run `.\start-real.cmd` without arguments. It sets offline flags, provisions a separate account, builds dist-real and serves UI and API together. Visit [health](http://127.0.0.1:8001/health) and confirm demo_mode is false. Then [sign in](http://127.0.0.1:8001) and process a fictional upload. Health alone cannot prove inference.

## Troubleshooting

- **Registry or certificate failure** — record the first failing command. Check permitted network access and trusted registry configuration or use matching offline wheels and npm cache. Keep TLS verification enabled.
- **Sign-in or mode mismatch** — verify the port and account store. Avoid mixing localhost and 127.0.0.1. If the label says Mode unconfirmed, restore API access and refresh before presenting.
- **Rejected upload** — check duration up to 30 seconds, non-silence, MIME, file size, extension and FFmpeg. WAV, FLAC, OGG, WebM, M4A, MP4, AAC and MP3 require valid readable audio. Split longer turns locally. If the microphone is denied, use an authorized local file.
- **Model unavailable or truncation** — verify Python 3.12, CPU packages, pinned cache and a shorter clip. Do not switch to fixture output under the real label. A failed process cannot publish a partial run.
- **Missing audio** — the built-in fixture has none. For a real upload check access, deletion and the selected clip. Check speaker labels manually.
- **Save conflict or disabled approval** — reload the current revision, replay, reapply justified edits, resolve pending items and check each flag after editing. Ensure an included patient finding remains.
- **Deletion pending** — release playback, restart and check pending erasure and storage as described in [Phase 7](PHASE7.md).
