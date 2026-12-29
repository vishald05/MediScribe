# Phase 4 evaluation

Run in PowerShell from the project root. No server, model loading or network access is needed.

## Reproduce the text baseline

```powershell
.\.venv\Scripts\python.exe -B -m evaluation.evaluate --text evaluation/provisional_marathi_dataset.jsonl
.\.venv\Scripts\python.exe -B -m pytest -q tests/test_metrics.py -p no:cacheprovider
```

The 30 provisional examples measure the current app extractor on supplied text. Each example has a unique local speaker key and uses the patient role for extraction. No ASR, speaker attribution or alert accuracy is measured. The hand audit in tests/test_metrics.py checks each fixture.

## Convert saved synthetic audio runs

Use a new local output directory each time. The converter validates the ten WAVs against the synthetic inventory. The legacy report lacks recording IDs and original hashes. Its exact filenames map to inventory IDs, then the unique role within each pair identifies the source clip. This assumes the same files were used for the saved run. Both model rows must agree on clip ID and role. The converter preserves non-demo transcripts, model IDs and revisions, reapplies current NLP, and assigns saved alerts by source clip. It never uses draft notes as references. If the extractor changes, regenerate the alerts before interpreting them as current system performance.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -B -m evaluation.convert --inventory data/pilot/synthetic.jsonl --audio data/marathi-clear --pairs data/marathi-clear/final.jsonl --out data/phase4-new
```

Without references this reports only coverage, transcript differences and flags. After independent adjudication, add `--annotations data/pilot/synthetic-annotations.jsonl` to that command with a fresh output directory, then run

```powershell
& $py -B -m evaluation.evaluate --records data/phase4-new/whisper.joined.jsonl --compare data/phase4-new/indic_conformer.joined.jsonl
```

These are previously seen synthetic regression clips. Keep them out of the volunteer pilot.

## Frozen pilot audio

Use [Phase 3](PHASE3.md) to validate inventory, freeze and verify a split, and run `evaluation.pilot join` once per model. Supply one actual Prediction file for exactly that split per checkpoint. A full annotation inventory is checked before selecting split IDs. The join requires the same unique recording IDs on both selected sides, matching audio hashes, adjudication, non-demo outputs and complete schema fields. Identity comes from the recording. Rebuild any joins made before speaker fields were included. Run `--records` alone for one model or add `--compare` with a second joined file for that same split. Compare matches by ID independent of row order and checks the full reference, speaker, role, consultation and hash.

Missing rows or fields are errors. Use `""` for an explicitly empty transcript, `[]` for zero mentions, and null for absent duration or unavailable evidence. Never substitute empty values for missing review or failed inference. Every mention requires a name, status, duration and both evidence fields. Alert keys are required but can be null when unassessed. Evidence spans are validated during preparation and excluded from matching.

## Formulas and conventions

- A zero denominator gives JSON null. Counts are pooled across records. Detection matches a multiset of (recording ID, speaker ID, role, symptom name). Each key contributes min(reference count, prediction count). A prediction can match only once per metric. Occurrence order is ignored. Exact matching adds status and normalized duration, including null. A wrong attribute therefore adds an exact FP and FN.
- TP is the matched count, FP = predicted − TP, FN = gold − TP. Precision = TP / predicted, recall = TP / gold and F1 = 2 TP / (predicted + gold).
- Status adds only the assertion label to the detection key. Divide matches by detected TP for conditional accuracy or all gold mentions for end-to-end accuracy. Polarity uses denied versus all other labels over all gold mentions. A missing positive earns zero. Missed negations are gold denied occurrences without matching denied predictions.
- Duration adds only a non-null normalized value to detection. Accuracy = matching values / known gold durations. Within each key pair identical values first, then count remaining paired values as wrong, leftover gold as missing and leftover predictions as spurious. Each metric matches independently. Only exact matching requires the same status and duration together.
- For legacy text and extractor output, normalize NFC, Marathi number words एक through दहा and decimal digits including २. दोन दिवस, २ दिवसांपासून and 2 दिवस become P2D. Supported units include days, weeks, months, hours and minutes. आठवडाभरापासून becomes P1W. Other legacy strings compare literally after trimming. Preserve कालपासून and आजपासून. No conversion between units. Linked audio rows use the normalized schema.
- Speech uses NFC and collapses whitespace, preserving case and punctuation. Words are whitespace tokens. Characters are Unicode code points including normalized internal spaces. Compute unit-cost Levenshtein per recording, breaking ties with diagonal, deletion, then insertion. Corpus WER or CER = sum(substitutions + deletions + insertions) / sum(reference units). Macro rate is the unweighted mean of defined recording rates, with its own record count. Empty references contribute insertions to corpus totals and are excluded from macro means. An empty prediction deletes every reference unit. Rates can exceed one.
- A model mismatch means the two normalized transcripts or exact symptom multisets differ. A reference error means either model differs from the adjudicated reference on either axis, including punctuation differences. This strict criterion measures any error, without grading clinical importance. Each recording counts once. Both wrong includes different errors. Identical wrong outputs count even when models agree.
- Paired error alerts require one consistent boolean decision per recording. An error with a flag is TP, an error without a flag is missed, a flag without an error is a false alarm, otherwise TN. Precision = TP / (TP + false alarms), recall = TP / (TP + missed errors). Unequal arrays fail. Single-model reviewer alerts use only explicit reviewer decisions about whether to flag, with a required prediction for each. These decisions do not establish transcription correctness.
