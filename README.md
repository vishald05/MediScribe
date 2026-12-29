# MediScribe-MR

A local Windows prototype for reviewing Marathi speech as English symptom notes. Use fictional cases only. The reviewer checks the audio and decides what belongs in the note. Approval records a local decision. It carries no clinical validation.

[Setup and troubleshooting](docs/SETUP.md) · [Five-minute viva and demo](docs/VIVA.md) · [Evidence and limitations](docs/EVIDENCE.md)

## First run

Extract the entire project to a short local path. Open PowerShell in the folder containing `verify.py` and `start-demo.cmd`. Use Windows x64, Python 3.12–3.14, Node 24 with npm, Edge and FFmpeg on PATH. Keep ports 8000 and 5173 free. Package installation may contact the configured registries.

~~~powershell
python -B verify.py
~~~

This creates a temporary clean install, builds the frontend, runs pytest and a demo benchmark, then drives Edge with isolated fictional accounts and generated audio. Expect a zero exit code. It leaves no installed project environment. To start the persistent demo after verification, run the following in the same project folder.

~~~powershell
.\start-demo.cmd
~~~

Create a local alias and private passphrase at the first prompt. Visit [the dashboard](http://127.0.0.1:5173) and check [health](http://127.0.0.1:8000/health) for `demo_mode=true`. Sign in. Choose **Open demo fixture** and **Process clips**. This fixture has no audio. The two scripted transcripts intentionally differ on fever. Review the flag, change fever to denied, retain cough for two days, save, approve and reopen. For a case with playback follow the [audio walkthrough](docs/VIVA.md). Stop with Ctrl+C.

| Path | What it does |
|---|---|
| Scripted demo | Every upload receives fictional text independent of its sound. Playback checks source linkage. |
| [Real inference](docs/SETUP.md#real-inference) | Separate CPU environment, account store and authorized cached checkpoints. No scripted fallback. |
| [Text evaluation](docs/EVIDENCE.md) | Runs the rule engine on provisional examples without ASR. |

## Project status

- **Implemented** — role-labelled clips, Whisper-led draft, IndicConformer comparison, evidence-linked edits, disagreement review, version history, local access control and revision-checked printing.
- **Verified locally** — see [checks and measured results](docs/EVIDENCE.md) for the difference between browser automation, simulated failures and earlier real inference. The small synthetic study found shared omissions.
- **Planned** — independent fictional consultations with adjudicated references and grouped evaluation. Phase 9 remains open. No automatic diagnosis, prescribing, speaker identification or measured time benefit.

## Maintainer guide

[Architecture and data lifecycle](docs/ARCHITECTURE.md) · [API](docs/API.md) · [Access and retention](docs/PHASE7.md) · [Testing](docs/PHASE8.md) · [Research outline](docs/PAPER.md)

The original snapshot was attributed to vishald05/MediScribe at `7de2fcb351897e507a5e388489075b1216b29137`. The Windows updates were developed in an extracted snapshot. Treat that attribution and `PROGRESS.md` as historical context.
