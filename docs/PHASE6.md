# Phase 6 · Versioned consultations

## Review workflow

Open a consultation to load a single SQLite snapshot with clips, active transcripts, evidence, draft or latest reviewed notes, flags and revision. Each mention keeps its Phase 5 evidence ID. This identifies a specific occurrence within a clip, role, model and transcript. Manual additions have reviewer-generated IDs.

- A successful process creates a new run and immutable generated draft. Earlier transcripts appear only in the history API. The read-only history panel shows the original draft and saved versions by run. Failed processing publishes nothing. An upload that already succeeded remains a separate change even if processing later fails.
- If either transcript, speaker, demo marker or extracted evidence changes on a clip, edits for that clip are withheld. Compare the previous versions and review the changed clip explicitly. New runs reset flag acknowledgments and approval. Repeated processing cannot clear an outstanding changed-clip check.
- Review every finding. Acknowledge each flag separately, including multiple flags for one mention. Editing the affected finding clears its checkbox in the UI. Pending items require a decision. The approval action requires at least one included patient finding and all checks. Doctor turns, questions, unresolved replies and rejected rows do not qualify.
- Unsaved edits display as a draft. Saving an edit, uploading, deleting or processing successfully invalidates current approval. Old approvals remain historical. Deleting a clip removes its active audio and filters its evidence from the current view. Historical text and backups remain. This is not a data-erasure operation.
- Another tab's save warns the editor without overwriting local changes. Copy any wanted edits before choosing **Discard edits and reload**. There is no automatic conflict merge.
- Use **Print / save PDF** to recheck the revision before printing. Approval saves the exact patient text. Print shows the consultation ID, revision, approved review ID when applicable, and demo or draft labels. Native browser print uses the displayed snapshot. Browser-added page headers and footers are controlled by the browser.

## Local API

Read `GET /consultations/{id}/notes` for the current revision and run ID. Clip upload, clip deletion and processing require an integer `X-Revision` header. Review PUT requires `revision`, `run_id`, `notes`, `approved` and a list of acknowledged IDs in `resolved`. For changed clips the ID is `changed-` plus the clip ID. Flag IDs come from `disagreements[].flag_id`. A stale or repeated write gets HTTP 409. Invalid or incomplete approval gets 422. Reload after conflicts. Processing checks the revision before inference and again in a short SQLite write transaction. The active run changes only after both outputs and the draft are ready.

`GET /consultations/{id}/history` returns historical runs, generated drafts, and review versions. Version history starts at migration. Previous overwritten transcripts cannot be recovered from an older database.

## Backup and rollback

Stop API servers before switching database files. The Phase 6 startup migration adds four tables to SQLite. Existing legacy tables remain. A file-backed legacy database receives a verified SQLite backup in a sibling `phase6-backups` directory before migration. Separate original copies for this workspace are under `data/phase6/pre-migration`. Treat copies as local private data. They contain database references to audio, not the audio itself.

The migration imports available legacy transcripts and matching edits by evidence ID. Legacy approvals require fresh review. Legacy rows lacking evidence IDs remain in the original tables and backup for manual reconciliation. After migration the legacy tables for inferences and reviews are no longer the active source.

For an exact pre-migration rollback, use the previous software with a fresh copy of the appropriate verified pre-migration database and matching original audio storage. Retain the new database for changes made since migration. To export the current view instead, use a new destination file. The legacy format supports only one review and one transcript per model per clip. Export leaves approval pending and preserves the full versioned source. Never point both app versions at the same working database or delete shared audio during testing.

```powershell
.\.venv\Scripts\python.exe -B -m app.migration data/phase1.db --downgrade-to data/phase6/legacy-demo.db
.\.venv\Scripts\python.exe -B -m app.migration data/phase2.db --downgrade-to data/phase6/legacy-real.db
```

Use the corresponding database and storage overrides for the older application. The existing launchers set their own paths. For a migration rehearsal use a separate copy and run `python -m app.migration <copy>` in the project environment. Re-running the upgrade does not create duplicate runs.
