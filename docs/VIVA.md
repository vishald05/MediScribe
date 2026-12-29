# Five-minute viva and demo

## Before the presentation

- [ ] Run [clean verification](SETUP.md) beforehand. Keep the result and [evidence table](EVIDENCE.md) open locally. Silence notifications and hide terminals with private data.
- [ ] Use a fictional local account and a clean browser profile. Check 127.0.0.1, the mode label and free ports. Start the launcher early. Rehearse once with a fresh case.
- [ ] Prepare a short fictional WAV of yourself saying **मला ताप नाही, पण दोन दिवसांपासून खोकला आहे.** Alternatively record it in the app. Do not use patient data. Check microphone permission, volume and clip playback.
- [ ] For the repeatable walkthrough use **Demo · Scripted fixtures**. The upload is for playback. Both text cards come from fixed scripts. For actual ASR follow the real-mode variation below.
- [ ] Keep the built-in fixture available. It has no source audio. Use local print preview and cancel before printing.

## Spoken script with actions

### 0:00–0:40 · Introduce the problem

“Listen for one short Marathi word, नाही. It changes a fever report into a denial. MediScribe-MR helps a reviewer check a Marathi conversation against a draft English symptom note. I’ll show where an error appears, how the reviewer corrects it, and a case where the software gives no warning. Everything I’m showing is fictional. Approval means a local reviewer accepted this revision.”

*Point to the mode banner.* “I’m using the scripted demo. The sound you’ll hear is my recording. The text is fixed in advance, so this demonstration tests the review workflow.”

### 0:40–1:30 · Enter the case

*Choose New consultation, type Fictional cough case, create the workspace and select patient. Upload the prepared WAV or record and save the sentence. Play it.*

“The patient says there is no fever and the cough started two days ago. I chose the patient role myself. If a doctor asks about fever, that question must stay out of the patient findings. Each turn has a separate clip ID. That lets us replay the right source even when one speaker has several turns.”

*Choose Process clips.* “The server validates the file. Here it returns two scripted cards. In real mode the server would decode the clip to mono 16 kilohertz and run both local recognizers.”

### 1:30–2:25 · Compare the evidence

*Point to the cards and replay the patient audio.*

“The Whisper fixture says मला ताप आहे. The IndicConformer fixture keeps नाही. That gives us a deliberate status conflict. Both mention the cough. The English draft starts from Whisper. A rule engine looks for symptom phrases, negation, uncertainty and duration in their clauses. It keeps the speaker, clip, model and text position so I can check the source.”

*Show the fever row and duration.* “The flag tells me where to look. It doesn’t tell me which answer is true. I heard the denial, so I’ll set fever to denied. I’ll keep cough as reported for two days. I also check the parts where the cards agree.”

### 2:25–3:20 · Save and approve

*Edit first, then tick I reviewed this flag. Choose Save draft. Return to the dashboard, reopen the case and check the saved status.*

“The saved correction is separate from the generated evidence. If a symptom was missing, I could select the source clip and enter the phrase I actually heard. I can reject unsupported findings. If another tab has saved a change, this version cannot overwrite it silently.”

*Resolve any pending checks, choose Approve final note and reopen. Select Print / save PDF.*

“Here is the approved revision. Check the fever denial, the cough duration, the review ID and the scripted label. The print view excludes the editing controls. Approval would reset after new evidence or successful reprocessing.”

### 3:20–4:15 · Show a failure

*Cancel preview and show the shared-error test in tests/test_metrics.py.*

“Consider a fictional patient reporting both fever and cough for four days. Suppose neither recognizer produces either symptom. The two empty lists agree and no disagreement alert appears. I would replay the source and add both missing findings. I would check each duration against the audio before approving.”

“We can test this failure pattern using a reference and two deliberately incorrect outputs. A missed alert counts against recall even when both recognizers made the same error. The test tells us how the scoring rule works. It cannot tell us how often this happens in practice.”

### 4:15–5:00 · Interpret and close

“For speech we count word and character edits against a reference. For alert recall we ask how many incorrect initial decisions were flagged. These answer different questions. An alert alone cannot fix a transcript.”

“The working parts are capture, comparison, review and versioned approval. The main unresolved question is how often alerts catch an actual draft error in independent conversations. We still need new fictional cases, separately checked references and a frozen test split. We have no measured reviewer time benefit.”

## Real inference variation

After [separate setup](SETUP.md#real-inference), confirm `demo_mode=false` on port 8001. Use the same fictional utterance and patient role. Show the actual **Real inference** cards and replay the source. Never promise the scripted conflict. If both miss a finding, use **Add a missing symptom**, choose the source clip, symptom and original phrase, then **Add reviewer finding**. Set status and duration from the audio. Reject spurious rows, resolve remaining checks, save, approve only if supported and compare the reopened revision with print preview. If the audio is ambiguous, leave a draft.

## Fallback plan

| Problem | Honest fallback |
|---|---|
| Microphone denied | Use the prepared fictional WAV. If unavailable, open the built-in fixture and skip playback explicitly. |
| Real model unavailable | Preserve the error. Announce the switch, open the isolated demo and show the scripted banner. Never present it as live ASR. |
| API down or build fails | Show the saved test log, architecture diagram and evidence table as historical records. Do not claim a live run. |
| Stale edit or uncertain evidence | Reload the latest version and replay. Leave it pending if unresolved. |
| Printer unavailable | Use preview only or show the saved revision with its approval label. |

Afterward close preview, remove temporary demo cases when authorized, sign out and stop the launcher. Follow [retention guidance](PHASE7.md) for external copies.
