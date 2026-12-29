# Phase 7 · Local access and data handling

Use only fictional consultations on a trusted, single Windows workstation. Keep all listeners on loopback. Do not use patient data or expose either server through a proxy, tunnel, port forwarding or a shared network. This is a prototype. No compliance or clinical safety determination has been made.

## First sign-in and existing data

Run `start-demo.cmd` or `start-real.cmd` in a local terminal. On first use the selected launcher requests a fictional lowercase alias and a private 14–256 character passphrase. Enter it only at the hidden prompt and the local sign-in screen. There is no default password or public registration. Use a new passphrase for each account. Use different Windows browser profiles for different users. Sign out when finished.

Demo and local model mode have separate account stores. Pre-existing consultations have no verified owner and remain inaccessible through the API. Creating an account does not claim them. Only the workstation operator should assign these records. The following commands are examples from the project root. Set the mode once in a **fresh PowerShell window** and close it afterwards.

| Mode | PowerShell database selection | Python executable |
| --- | --- | --- |
| Demo | `$env:MEDISCRIBE_DATABASE_URL='sqlite:///./data/phase1.db'` | `$py='.\.venv\Scripts\python.exe'` |
| Real mode | `$env:MEDISCRIBE_DATABASE_URL='sqlite:///./data/phase2.db'` | `$py='.\.venv-real\Scripts\python.exe'` |

To provision another local account run `& $py -m app.accounts create`. To assign **all unowned consultations in the selected database** to one existing alias, run `& $py -m app.accounts assign-unowned` and enter that alias. Use this only after verifying that they all belong to that user. Otherwise keep them locked pending individual ownership review. This command cannot transfer existing grants. Keep aliases fictional. Never put passphrases on the command line.

## Access rules

| Operation | Owner | Explicitly granted reviewer | Others |
| --- | --- | --- | --- |
| List, read, stream audio, see drafts, transcripts and history | Yes | Yes, for the granted consultation | No |
| Edit, approve, print and access approved export | Yes | Yes | No |
| Add or delete clips, process, delete consultation | Yes | No | No |
| List, grant or revoke reviewers | Yes | No | No |

Each signed-in user may create a new consultation and owns it. Owners use **Reviewer access and deletion** in the workspace. Grants are per consultation and include its history. Revocation blocks subsequent requests. The UI checks access on focus and every 30 seconds while idle. Already delivered text, downloads, in-flight responses and native browser prints cannot be recalled. The app print button checks permission and revision again before printing.

The static UI, sign-in and basic health status are public on loopback. [Starlette authentication](https://www.starlette.io/authentication/) resolves an opaque HttpOnly, SameSite=Strict session cookie to a server-side SQLite session. Server records contain a digest of a random session identifier and an eight-hour absolute expiry. Logout revokes it. Expired records are removed at subsequent successful login. Passwords use independently salted scrypt with N=16384, r=8, p=5 and constant-time verification, following [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Failed attempts are limited to 12 per minute per server process, shared across this local workstation. The counter resets on restart.

The API checks database permissions for each request, including the consultation behind a clip ID. Missing sessions return 401. Unavailable resources return 404. Writes require the application header, origin checks when supplied, and existing revision checks for content changes. Cookie scope is host-wide across ports. Trust all local processes on this machine. Local HTTP has no TLS or Secure cookie flag. No passphrases or session secrets are placed in the client bundle, application local storage or application logs.

## What leaves the machine

- Normal review traffic uses only 127.0.0.1. Demo serves the UI on 5173 and API on 8000. Real mode serves both on 8001. Credentials travel from the local form to the local API. Audio, metadata, notes and audit events stay on the workstation. The demo supplies scripted text regardless of uploads. The real launcher uses cached models with Hugging Face offline and telemetry disabled.
- Setup is separate. The demo launcher runs pip and npm on launch. These may contact configured registries for dependency metadata and downloads, revealing network address, requested packages and client metadata. Previously authorized model provisioning can contact the model host with checkpoint identifiers and authentication. Phase 7 performed no model download. The application has no cloud transcription, hosted authentication or external analytics.
- Browser sync, password saving, browser extensions, OS backups, shared printers, PDF destinations, network drives and administrator tools are outside application control. Disable sync and use local output destinations. Do not share or publish test artifacts. The local operator is trusted and can read SQLite, audio, backups and CLI-generated files directly.

## Intake, retention and deletion

- The API clamps the file limit to 1–12 MiB even for older environments configured at 100. It limits total multipart input to that limit plus 64 KiB, including uploads without Content-Length. One audio part is allowed. The framework may spool to temporary disk. The app copies at most 64 KiB per read to a random server filename. Extension, media type, container signature and FFmpeg decode checks run before database publication, including demo mode. See [OWASP file upload guidance](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
- FFmpeg accepts restricted pipe input and selected formats, with a 30-second subprocess timeout, a single 64 MiB allocation ceiling, and limited probing. Output is mono 16 kHz with a short overrun probe. Empty, silent, nonfinite, malformed and over-30-second clips fail. Two concurrent intake decodes are allowed per process. This does not cap total machine memory or provide a process sandbox. No converted audio file is persisted.
- **Manual retention policy for this fictional pilot**. Delete test consultations at the end of their purpose, within 30 days of creation. Review local storage weekly. The owner must explicitly delete records. There is no background expiry of consultations. On startup review any pending file removals. Remove abandoned upload files after comparing them to the database during an offline maintenance window. Never delete unmatched files blindly.
- Clip deletion removes the stored file and its references from legacy rows, all run transcripts, generated findings, evidence, flags, reviewed mentions and saved output. It clears approvals for affected versions. This supersedes Phase 6 history retention for deleted evidence. Unrelated clips remain. Delete the entire consultation to erase all versions, membership and user-entered content such as a title. Deletion cannot identify unrelated free text copied elsewhere.
- File removal is recorded in the same SQLite transaction as logical deletion. If Windows locks a file, access is removed, the API reports pending cleanup with 503, and the next startup retries. Stop playback and restart. Confirm the `pending_erasure` table is empty and check the local audio folder. Physical pages, free space and offline copies are outside logical deletion guarantees.
- Back up before migrations using SQLite backup and an integrity check. Restrict backup access to the operator and use encrypted local storage. Preserve a matching audio snapshot separately if recovery requires it. The project database backups contain database rows, including credential hashes for provisioned databases, and do not copy the audio. Keep backups at most seven days after migration verification under this proposed manual policy. Inventory existing copies before removal. No earlier work or backups were removed in this phase. Apply erasure decisions and invalidate restored sessions before reopening a restored copy. Never serve a legacy export without equivalent access controls.
- Original uploads outside the app, earlier smoke-test folders, evaluation JSONL, reports, PDFs and printed copies require separate operator cleanup at the same deadline. No server export files are generated by the print endpoint. Keep data under ignored local directories. Git ignore rules do not remove tracked files. Check staged paths and secret scans before any future authorized Git use.

## Audit and remaining reviews

The local `audit_events` table records UTC time, opaque actor ID when authenticated, authorized consultation ID when known, operation and HTTP result. Events include sign-in and logout, denied requests, account creation and assignment, grants and revocations, reads, playback, processing, edits, approvals, exports and deletions. Early refusals may have only the generic request event. No bodies, passwords, tokens, audio, filenames, titles or transcript text belong in logs. Launcher access logs are disabled. Review failed sign-ins, unexpected grants and unsuccessful erasure weekly. The proposed audit retention is 90 days with manual restricted cleanup. The log is local, best effort and mutable by the operator.

Before wider use, obtain independent security, privacy and clinical review. Outstanding work includes protected workstation accounts and disk encryption verification, key and credential recovery, session management across devices, stronger rate limiting, hardened media isolation, storage quotas, automated retention and restore drills, tamper-resistant audit, dependency patch review and review of consent and incident procedures. Continue using SQLite and local processing. Revisit infrastructure only with measured need.
