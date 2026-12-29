# What the evidence supports

Use these checks to verify the workflow locally. Keep all private reports and recordings outside Git.

## Reproducible without private data

Run `python -B verify.py` from a clean project copy as described in [setup](SETUP.md). The Phase 10 Windows run passed 91 Python tests, the TypeScript/Vite production build and headless Edge 159.0.4402.78. The local session used Python 3.14.6, Node 24.18.0 and npm 11.16.0. One Starlette TestClient deprecation warning remains.

- `tests/phase1.cjs` and `tests/phase6.cjs` check scripted disagreements, review, source replay, restart, stale edits, history, deletion, print layout and PDF. `tests/phase7.cjs` checks separate users, grants and revocation.
- `tests/phase8.cjs` checks mode labels, repeated actions, actual API downtime, controlled microphone denial and **injected** model failure. The real-mode badge shows configuration. Only a successful non-demo transcript establishes inference. No physical microphone, audible device or printer check in this pass.
- After the demo launcher creates .venv, stop the servers and run the following. The second command uses text alone.

~~~powershell
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py -p no:cacheprovider
.\.venv\Scripts\python.exe -B -m evaluation.evaluate --text evaluation/provisional_marathi_dataset.jsonl
~~~

Expect nine metric tests and 30 development records with 42 exact matches, zero extra or missing mentions. These provisional examples informed development. They cannot estimate recognition accuracy. See [metric conventions](PHASE4.md) and [development results](PHASE5.md).

## Limits of the checks

Use [real setup](SETUP.md#real-inference) to run the two checkpoints on authorized fictional WAVs. Private audio measurements are excluded. Scripted review tests cannot establish clinical accuracy. Independent grouped evaluation remains outstanding.
