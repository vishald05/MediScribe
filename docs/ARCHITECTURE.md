# Architecture and data lifecycle

## From audio to an approved revision

~~~text
Edge → React / TypeScript → FastAPI on loopback → SQLite metadata
                                  ↓
                        private source file by ID
                                  ↓
        scripted demo text OR local decode and two real recognizers
                                  ↓
     processing run → generated evidence and flags → review versions
                                  ↓
                     current approval → browser print
~~~

1. `src/App.tsx` and `src/api.ts` sign in, select the role and upload one turn at a time. The role is supplied by the operator. There is no voice identification. The browser can also record with permission.
2. `app/security.py` checks session, host, origin and write headers. `app/main.py` resolves owner or grant and checks revisions. `app/storage.py` bounds intake and validates media with `app/audio.py`. SQLite holds metadata. Original audio lives under the launcher’s storage directory. The built-in fixture is a placeholder without a file.
3. `app/demo.py` supplies scripted transcripts. Real processing decodes mono float32 at 16 kHz and calls both pinned adapters in `app/models.py`. Whisper uses Marathi transcription without timestamps. IndicConformer uses a checked TorchScript preprocessor, ONNX encoder and Marathi masked greedy CTC. Local caches are required. Health does not load models. The request runs synchronously.
4. `app/nlp.py` matches explicit symptom phrases, negation, uncertainty and duration within clauses. It retains phrase, character offsets, role, clip and model. Offsets are text positions. Do not treat them as timestamps. Within each clip, speaker role and symptom, it aligns repeated mentions and flags omissions, contradictory statuses, duration differences and uncertainty. Indic-only findings start pending. Review agreements too.
5. `app/db.py` and `app/versions.py` separate clips, processing runs, generated drafts, review versions and the active workspace pointers. A successful run publishes its evidence together. A failed run leaves prior successful results intact. Reprocessing invalidates approval. Corrections are tied to evidence IDs and changed evidence needs rechecking. Upload or deletion makes previous approval unusable. A stale write returns 409.
6. `src/components.tsx` supports rejection, correction and manual additions linked to a source. Approval requires a current nonempty patient note and explicit resolution of pending checks. Doctor questions stay out of the patient note. The print button rechecks access and revision. Approved text comes from the saved review. Draft output remains visibly marked.

## Lifecycle and trust boundary

| Stage | Operator responsibility |
|---|---|
| Collection | Use fictional speech. Obtain permission for volunteer recording and follow [withdrawal and exclusion rules](PHASE3.md). Keep identifiers outside the project. |
| Access | Only the owner manages inputs, processing and grants. Named reviewers can read history, edit, approve and export. Revocation cannot recall delivered content. |
| Retention | Review weekly and manually delete pilot cases within 30 days or earlier when no longer needed. No automated expiry. Remove separate exports, original copies and research artifacts under the same policy. |
| Erasure | Clip removal scrubs linked run and review evidence, including historical output. Delete the consultation to remove remaining data. If physical deletion is pending, stop playback, restart and check the storage directory and `pending_erasure`. |
| Recovery | Before migration take an integrity-checked SQLite backup. Protect matching audio separately. The database backup alone cannot restore it. Apply erasures and invalidate sessions before restoring service. Proposed manual limits are seven days after migration verification for backups and 90 days for audit records. |
| Audit | Inspect denied access, grant changes, exports and failed deletions weekly. Audit stores operation metadata, omits transcript bodies and remains locally mutable. |

Setup can contact registries and authorized model hosts. Normal traffic stays on loopback. Local HTTP, browser sync, machine administrators, printers, exported PDFs and backups are trust boundaries. Protect the workstation and use local destinations. No application-level database encryption or compliance assessment. See [access, backup and incident guidance](PHASE7.md) and [migration notes](PHASE6.md).
