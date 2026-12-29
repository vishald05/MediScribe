# Phase 8 · Local verification

## Clean installation and checks

Use a Windows x64 terminal in the folder containing package.json and verify.py. Install Python 3.12–3.14 x64, Node.js 24 with npm, FFmpeg on PATH and Microsoft Edge. Close the local app so 127.0.0.1 ports 8000 and 5173 are free. The script stops on failure and returns a nonzero exit code.

~~~powershell
python -B verify.py
~~~

This command copies source, tests, configuration and the fictional text fixtures to a fresh temporary directory. It creates a new virtual environment with the selected Python interpreter, installs exact binary packages from requirements.txt, runs pip check and npm ci, builds TypeScript and Vite, runs pytest, benchmarks two generated WAV tones, then runs the headless browser checks. Playwright Core is locked with the other npm dependencies. It uses the installed Edge browser. The temporary workspace is removed on exit. The user's virtual environments, node_modules, databases and .env stay outside the copy.

The normal installation may contact the configured Python and npm registries. It can reuse downloaded packages. For an offline installation, provide a local wheel directory matching the interpreter and a populated npm cache. On this workstation the following uses the existing 3.12 interpreter only to create a separate clean environment.

~~~powershell
.\.venv-real\Scripts\python.exe -B verify.py --offline-wheels .cache/phase2-wheels
~~~

Only pinned base and test dependencies are installed, even when the wheel directory also contains optional packages. The Python minimum follows the pinned NumPy wheel requirement. Run from the source root. The normal checks do not rely on an editable installation or installed package metadata.

To reproduce the individual steps in a **new, disposable source copy** without local data or .env, use the commands below. Stop on the first error. npm ci replaces node_modules in its working directory.

~~~powershell
python -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --only-binary=:all: -r requirements.txt
& $py -m pip check
npm.cmd ci --no-audit --no-fund
$env:VITE_API_URL = 'http://127.0.0.1:8000'
npm.cmd run build
& $py -m pytest -q --tb=short -p no:cacheprovider
& $py -m tests.benchmark_demo
& $py tests/browser_phase6.py
~~~

## Coverage and interpretation

- The backend uses temporary SQLite, generated local accounts, real session checks and synthetic WAVs. The integration test creates a consultation, uploads separate tones, checks bytes and speaker linkage, processes and compares, corrects the fever disagreement, approves, reloads, checks exported text and deletes one source while preserving the other. A concurrency test synchronizes two processing requests at one revision and requires one success, one conflict and one committed run.
- The browser runner starts the built UI without the API first. Sign-in must report unavailability and permit retry. It then starts isolated API processes for standard demo checks, restart and failure cases. The Phase 8 script uses Edge's denied microphone permission and a fake media device. No speech is recorded. Rapid create, process, save and approve clicks must each issue one write. Browser checks include authenticated playback, reviewer grants, conflicting tabs, restart, deletion, print layout and PDF generation.
- Speaker tests deliberately swap filenames and check the selected roles against the exact source bytes. They also reject attempts to substitute the speaker or source clip on review. The application cannot infer whether a human actually selected the right role.
- Real-mode failure tests inject loader exceptions separately for both checkpoints and prohibit fixture use. The browser also runs with demo mode disabled and an injected Whisper load failure. These checks exercise failure handling without loading weights. They do not establish model availability, recognition quality or real inference latency.
- The benchmark uses an isolated in-process FastAPI TestClient on CPU. It reports two upload and validation times separately, followed by five processing requests for a pair of one-second, mono 16 kHz tones. Processing includes application logic, review generation, SQLite, session checks and auditing. The model text is scripted. Windows working-set values are for this Python process before and after processing and its lifetime peak. They exclude Edge, the FFmpeg child process and GPU memory. The peak includes startup and account setup. The measurements are descriptive and have no performance threshold.

## Opt-in model and hardware checks

Only if separately authorized, follow the Phase 2 CPU model setup and use the existing local smoke command with two different authorized fictional Marathi WAVs. For example, from a private local folder under data, pass the paths to start-real.cmd as shown below. This requires reviewed, pinned model files already in the local cache. Output includes transcripts, so keep it local. The verifier and proposed workflow never invoke this command.

~~~powershell
.\start-real.cmd .\data\private\fictional-a.wav .\data\private\fictional-b.wav
~~~

A physical microphone, speaker audibility, a physical printer and GPU inference require independent device checks. Do not use patient recordings.

## Inactive CI proposal

[docs/ci/phase8.yml](ci/phase8.yml) is a proposal outside the active workflow directory. It has only a manual trigger, read-only repository permissions, job-local FFmpeg and no model, credential or recording inputs. The job assumes this project is at the checkout root and Edge is installed on the Windows runner. It does not publish artifacts or deploy anything. Before any future use, review action revisions, runner availability, package sources and cost, then obtain permission. Only the local YAML structure was checked. No hosted job was submitted.
