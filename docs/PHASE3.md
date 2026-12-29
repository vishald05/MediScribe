# Phase 3 · Marathi volunteer pilot

The repository includes fictional scripts only. Keep audio and review materials local.

## Before recording

The [24 approved turns](../evaluation/pilot_scripts.csv) include T02 “मला ताप आहे.” and T04 “मला ताप नाही.” The first affirms fever and the second denies it. T01 and T03 deliberately repeat the question. Keep all four in G01. The doctor asking a question does not establish a patient symptom. Reset changed turns to pending and re-review them before use.

Plan 12 separate fictional encounters, two adjacent turns each, one WAV per turn. This is a workflow pilot, with no publication sample-size or performance claim. Use different volunteer pairs across at least three independent groups. One recurring doctor can connect the entire dataset. Never rename a returning speaker to manufacture independence. The sheet covers positive, negative, uncertain, multiple symptoms, repeated mentions, doctor questions, mixed Marathi and English, and low fan noise. Keep speech intelligible. Avoid bystander voices and private locations in the recording.

1. Resolve script edits in the fictional master, re-review changed wording, and keep a dated approval record with the script revision privately. Only mark a local row approved after actual review. The tool checks the entered status, not the authenticity of consent or approval.
2. Recruit willing volunteers acting the scripts. Explain local recording, transcription, evaluation, who can listen, planned retention and deletion date, and how to decline, pause or withdraw. Agree on permitted uses before capturing anyone. Do not use real patients, histories, names, addresses or identifiers. Obtain documented opt-in from every speaker. Keep the consent record and identity-to-code key separately, outside this workspace, accessible only to the collector.
3. Use the local intake sheet below. Assign stable random numeric pseudonyms without personal meaning. Use one consultation ID per encounter. Both speakers in an encounter share that ID. Keep the role and language fields aligned with the approved script. Use a new recording ID for every retake. Keep identifiers out of filenames except the recording code.
4. Exclude missing or withdrawn permission, accidental personal content, unapproved scripts, wrong roles, missing or unreadable audio, severe clipping, inaudible speech and duplicates. Keep an isolated exclusion log with code, date, reason and action. Re-record if appropriate. Do not silently trim, impute, fill missing references from scripts or count excluded takes. Supply an eligible-only intake file to preparation.
5. On withdrawal stop use immediately, locate every affected turn via the private key, restrict access and follow the agreed removal procedure for audio, transcripts, labels, predictions, copies and backups. Record completion privately. Retire affected manifests and results. Build a new version from remaining eligible material and recheck isolation. Never silently replace a held-out example or move previously seen data into a new test set.

Treat voices as identifying even with coded filenames. Keep all live material under ignored `data/pilot/` on local access-controlled storage. The ignore rules are a safeguard, not encryption. Check proposed file lists before any future version-control activity. Never force-add local data. The ten earlier Phase 2 recordings and their model outputs are outside this pilot.

## Data dictionary

Use UTF-8 JSONL with one object per line, no blank lines, duplicate keys or extra fields. Use separate files per kind and one row per recording ID in each file. The [machine-readable schema](../evaluation/pilot.schema.json) describes one pilot row. The CLI additionally checks links, bounds, labels, actual files and duplicate content.

| Material | Fields and interpretation |
| --- | --- |
| [Legacy fixtures](../evaluation/provisional_marathi_dataset.jsonl) and [fictional example](../evaluation/fictional_example.jsonl) | Text only. `id` is mr- plus three digits. `text`, `notes` and provisional `gold_symptoms` are authored examples. Legacy durations may be surface text. These examples have no recording, consent, review or prediction provenance and do not enter audio splits. |
| Sheet | `script_id` identifies the turn, `scenario_id` groups related variants. `case_type`, `condition` and `script_mr` guide the actor. `script_review` inherits the master decision. Keep `review_comment` non-identifying. Script and grouping fields are checked against the master. |
| All pilot rows | `schema_version` is the string `"1"`. `kind` is `recording`, `annotation` or `prediction`. `recording_id` is R plus 3–8 digits. `audio_sha256` is the lowercase SHA-256 of the whole WAV and must match across files. |
| Recording | `speaker_id` and `consultation_id` use S and C followed by 3–8 digits. `script_id` and `scenario_id` use T and G followed by 2–6 digits. `speaker_role` is doctor or patient. `language_mix` is mr or mr-en. `condition` is quiet or fan. Only `script_review=approved` and `consent=granted` are eligible. |
| Audio | `audio_file` must equal the recording ID plus .wav. Mono 16 kHz PCM16, 1–480000 frames in `samples`. `pcm_sha256` hashes only the decoded PCM bytes. The validator rejects repeated file or PCM hashes, including changed header metadata. Re-encoded near-duplicates require manual checks and common grouping. |
| Annotation | `annotation_version` is a positive integer. `review_state` is draft, in_review, adjudicated or excluded. `reference_transcript` is the verbatim speech. `gold_symptoms` lists mentions. `gold_disagreement` is a reviewer decision on whether the paired system outputs warrant a review alert, or null when unassessed. |
| Prediction | One model run per file. `model_id`, `revision` (40 lowercase hexadecimal characters), `is_demo` (false), `predicted_transcript`, `predicted_symptoms`, `predicted_disagreement` (boolean or null). Use actual output and an explicit conversion to the pilot schema. Phase 2's paired report is not this format. |
| Each mention | `english_name` uses the schema vocabulary. `status` is reported, denied, unclear or question. Preserve order and repeated occurrences, even when assertions differ. Use an empty array if there is no mention. |
| Normalized duration | `duration` is null, one positive ISO 8601 unit (P2D, P1W, PT3H), or a preserved relative expression (कालपासून, आजपासून). Never guess a duration. |
| Evidence | Both `evidence_chars` and `evidence_ms` are required keys. Use null when unavailable or an object with integer `start` and `end` measured from zero, end exclusive. Count Unicode code points in the stored transcript, not UTF-8 bytes. Measure audio milliseconds from the start of the clip. Reference and prediction offsets refer to their own text. |

For example, in the fictional text “मला खोकला आहे.” the span `[4,9)` covers “खोकला”. An illustrative mention, with no human review or audio claim, is

```json
{"english_name":"cough","status":"reported","duration":null,"evidence_chars":{"start":4,"end":9},"evidence_ms":null}
```

## Review and adjudication

The first fluent reviewer listens to the audio and transcribes what was actually said, preserving repetitions, denials and code-switches. Annotate each mention independently. Mark a doctor's question as question. Do not infer a patient assertion from it. A second fluent reviewer independently checks the transcript, evidence, scope and normalized duration before seeing predictions. Log disagreements by recording and mention. Resolve them by listening together or refer to another fluent adjudicator. Keep unresolved items in review or exclude them with a reason. Increment the annotation version for changes and retain prior decisions privately. Only a documented resolution can be marked adjudicated. After locking references, separately assess alert labels for the specific comparison, without revising the reference to match a model.

## PowerShell workflow

Run from the project root. All output commands create new files and refuse to overwrite. The local `data/pilot/intake.csv` already exists. On a fresh workspace initialize it once.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -m evaluation.pilot schema
& $py -m evaluation.pilot validate fixtures evaluation/provisional_marathi_dataset.jsonl
& $py -m evaluation.pilot validate fixtures evaluation/fictional_example.jsonl
if (!(Test-Path data/pilot/intake.csv)) { & $py -m evaluation.pilot init --out data/pilot/intake.csv }
```

After approval and consent, complete the sheet and place coded WAVs in `data/pilot/audio/`. Stop on any nonzero exit. Run the following **before tuning**.

```powershell
$rec = 'data/pilot/recordings.jsonl'
$manifest = 'data/pilot/split-v1.json'
& $py -m evaluation.pilot prepare --sheet data/pilot/intake.csv --out $rec
& $py -m evaluation.pilot validate recordings $rec
& $py -m evaluation.pilot freeze --recordings $rec --seed 42 --out $manifest
& $py -m evaluation.pilot verify --recordings $rec --manifest $manifest
Get-FileHash $manifest -Algorithm SHA256
```

Archive the manifest and its digest separately under restricted access. Freeze the reviewed reference version before scoring. The manifest binds recording metadata and audio, not future annotation edits. The CLI refuses to replace the same file. Independent storage of the digest is needed to detect deliberate replacement. A custodian should keep held-out material inaccessible during development.

The algorithm joins all recordings connected directly or indirectly by speaker, consultation, script, scenario or audio hashes. Duplicates are rejected before allocation. At least three connected components are required. Sort components largest first and break ties by a seeded SHA-256 of the sorted IDs. Assign each intact component to the greatest shortfall against 70% train, 15% development and 15% held-out, reserving an independent group for each empty split. Targets are approximate. Inspect actual counts. If impossible, collect independent groups. Never relax speaker separation or try seeds to optimize scores.

Use train for fitting and dev for iteration. Verify the unchanged manifest before each join. Only the selected split's complete set of predictions is accepted. The example uses dev. After locking all choices, apply the same commands once to heldout with its own inputs and outputs.

```powershell
$ann = 'data/pilot/annotations-v1.jsonl'
$pred = 'data/pilot/dev-predictions.jsonl'
& $py -m evaluation.pilot validate annotations $ann --recordings $rec
& $py -m evaluation.pilot validate predictions $pred --recordings $rec
& $py -m evaluation.pilot join --recordings $rec --manifest $manifest --annotations $ann --predictions $pred --split dev --out data/pilot/dev-joined.jsonl
& $py -m evaluation.evaluate --records data/pilot/dev-joined.jsonl
```

See [Phase 4](PHASE4.md) for the evaluator, explicit empty transcript handling, corpus and per-recording rates, mention matching and alert definitions. Regenerate older joins to include speaker and consultation IDs. Synthetic test outputs remain separate from pilot results.
