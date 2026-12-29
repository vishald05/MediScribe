# Local API contract

Use `http://127.0.0.1:8000` for demo and `http://127.0.0.1:8001` for real mode. Interactive docs, ReDoc and OpenAPI routes are disabled. The route definitions in `app/main.py` and `app/security.py`, payloads in `app/schemas.py` and browser client `src/api.ts` are the contract.

## Session and revision rules

- Send `X-MediScribe: 1` on every write, including login. Use JSON except for multipart uploads. Use a permitted loopback host and origin. Retain the HttpOnly, SameSite Strict cookie with `credentials: 'include'`. Do not copy it into scripts or logs. Sessions expire after eight hours.
- Public `GET /health` returns status, demo_mode, device and model metadata. An unloaded checkpoint can be unprobed. `POST /auth/login` takes username and password from the local form. `GET /auth/me` returns the signed-in username. `POST /auth/logout` revokes the session.
- All remaining operations require sign-in. Below, `C` means `/consultations/{consultation_id}`. Read the current `revision` from `GET C/notes`. Send it as `X-Revision` where marked **header**. Refresh after every change. Never retry a stale approval automatically.

| Method and path | Access and behavior |
|---|---|
| GET /consultations | List accessible cases and pending or approved status |
| POST /consultations | Create as owner with `{"title":"Fictional cough case"}` |
| POST /demo/consultation | Demo only. Creates one patient placeholder without audio |
| GET C/access | Owner or granted reviewer. Current revision |
| GET C/reviewers, PUT C/reviewers | Owner only. List aliases or grant/revoke with `{"username":"reader","enabled":true}` |
| GET C/clips | Owner or granted reviewer. Source metadata |
| POST C/clips?speaker_role=patient | Owner, **header**. One multipart field `audio`. Role is `doctor` or `patient` |
| GET /clips/{clip_id}/audio | Authorized source playback. Missing media or built-in placeholder returns 404 |
| DELETE /clips/{clip_id} | Owner, **header**. 204 on success |
| POST C/process | Owner, **header**. Processes current clips and publishes a new snapshot only on success |
| GET C/transcripts | Active transcripts with clip, model, speaker and `is_demo` |
| GET C/notes | Current snapshot including revision, run_id, review_id, needs_processing, clips, transcripts, evidence, notes, disagreements, resolved, approved and approved_text |
| GET C/history | Accessible runs, generated drafts and saved review versions |
| PUT C/notes/review | Owner or granted reviewer. JSON fields `revision`, `run_id`, `notes`, `resolved` and `approved`. Carry forward evidence IDs and sources. Send the complete edited notes and acknowledged flag IDs. Save false for draft or true for explicit approval |
| GET C/export?revision=N | Rechecks access and revision. Returns revision, approved, approved_text and review_id. Unapproved text is null. Browser renders the print view |
| DELETE C | Owner, **header**. 204 on successful deletion |

## Check the contract

~~~powershell
Invoke-RestMethod http://127.0.0.1:8000/health
~~~

For authenticated checks use the UI and observe HTTP status and method in Edge. Avoid saving network traces. For a repeatable example see `tests/test_phase8.py` and `tests/test_phase7.py`. On a fresh fictional case, fetch notes, upload with its revision, fetch notes again, process with the new revision and review against the returned run. An old revision should fail with 409.

| Status | Response |
|---|---|
| 401 / 403 | Sign in again or check write header and origin |
| 404 | No access, missing resource, fixture audio or no clips to process |
| 409 | Reload and reconcile run or revision, or check mode |
| 413 / 415 / 422 | Check size, format, required fields, decoding or review decisions |
| 429 | Wait before another sign-in attempt |
| 503 | Check model availability or pending physical erasure. Follow [troubleshooting](SETUP.md) |
