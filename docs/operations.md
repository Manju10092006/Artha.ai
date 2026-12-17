# Running and recovering Artha

The active service is `backend.api:app`. This guide covers the workspace implementation and supersedes the older Lens deployment and owner store prototype notes for these routes. Keep **hosted private data disabled**. With no mode configured, the API exposes the bundled public examples and cannot open a private vault. Legacy HTTP endpoints are blocked even in local mode. The historical SQL response tests use `tests/legacy_fixture.py` in isolation.

## Start and verify

Use Python 3.13 with SQLite serialization support. From the repository root in PowerShell, create and activate a project virtual environment and install the direct pins.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
python -m unittest discover -s tests -v
```

For a **local** private workspace, choose three pre-existing private directories outside every checkout, web root and sync client. Restrict NTFS permissions to the service account and use encrypted storage. On Unix, create directories with mode 0700 and use umask 077. Keep a separately protected offline copy of the key. Example paths are illustrative.

```powershell
$env:ARTHA_DATASET_MODE = "local-development"
$env:ARTHA_DATABASE = "D:\ArthaData\workspace.sqlite3"
$env:ARTHA_KEY_FILE = "E:\ArthaKeys\workspace.key"
$env:ARTHA_BACKUP_DIR = "F:\ArthaBackups\workspace-v1"
python -m uvicorn backend.api:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```

An absent database initializes a new vault. If the specified key file does not exist at first initialization, Artha generates it. An existing database requires its matching key. Confirm the intended disk is mounted and paths are correct **before** startup. A new empty database can conceal a missing mount. Never use a previous marketing database as the target.

Check `Invoke-RestMethod http://127.0.0.1:8000/health` for `status=ok`. Check `/api/session` for the expected `enabled` flag. Use the frontend's same-origin proxy bound to loopback. Preserve the Host header and URL scheme. Keep private mode off reverse proxies, tunnels, LAN interfaces and shared or untrusted machines. Do not deploy Vite's development server. The local API refuses to initialize private mode when RENDER or VERCEL is set. Those environment checks supplement the operator's network restrictions.

## Security model and data flow

```mermaid
flowchart LR
  Client[Workspace] -->|Same origin| Gate[FastAPI boundary]
  Gate -->|Public sample| Engine[Validated analytical plan]
  Gate -->|Session digest| Identity[Account lookup]
  Identity -->|Verified owner and dataset ID| Vault[SQLite WAL]
  Vault -->|Authorized decryption| Parse[Immutable CSV snapshot]
  Parse --> Engine
  Engine -->|Result and evidence| Client
  Vault -->|Online snapshot| Backup[Encrypted archive]
```

1. The browser sends a server-issued cookie. The server hashes it and joins a live session to the account. An opaque owner UUID comes only from that lookup. Scope all private lookups to both owner and resource. Missing and foreign resources both yield 404. No admin role, tenant sharing, external AI request or browser-supplied ownership exists in these routes.
2. A named CSV is validated before persistence. File content stays in memory during parsing. The database stores an immutable upload, authenticated metadata and a new random ID. Re-upload and role correction create independent versions. Send the full role map for a revision. Deleting a dataset removes dependent saves in the same transaction. A saved analysis stores a validated plan and title for recomputation. Raw conversation turns stay outside the vault.
3. Each request resolves the selected dataset. Immutable parsed snapshots are private to the owner and dataset pair. A cache hit still requires a live ownership check. Up to 128 entries and 500,000 cells share this in-process cache. Cell counts are a proxy for memory, not a byte guarantee. The public sample is preloaded. A constrained plan executes on the snapshot without generated SQL or a remote provider. Client-supplied previous plans are revalidated on the current schema.
4. SQLite handles atomic quota checks, data and identity on one host. Connections are short lived. A writer lock reduces SQLite retry waits and BEGIN IMMEDIATE serializes check-and-insert across connections. WAL allows readers alongside the writer. SQL uses bound values and predetermined statements. Schema version 1 creates tables for accounts, sessions, datasets, saved plans and the key marker. Owner-scoped primary keys, a unique handle and expiry indexes support access. Unknown versions fail startup. Back up and rehearse future migrations on disposable copies before rollout.

SQLite suits this small single-worker installation. Shared file storage and multiple replicas need a different coordination model. Evaluate PostgreSQL with independent row policies and private encrypted object storage before scaling out. Transactional metadata needs differ from columnar analytics on large datasets. A hosted identity provider with verified OIDC sessions and MFA should replace local password management before accepting hosted private data. No external provider or billing setup is required for this build.

### Authentication and keys

- Handles use 3–40 ASCII letters, digits, dot, underscore or hyphen and are stored in lowercase. Passwords must be 12–128 characters. Password hashing uses Argon2id with 19 MiB, two passes, parallelism one and random salts, following [OWASP password storage guidance](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).
- Registration and successful recovery return a new one-use random recovery code. Keep it in a password manager. Recovery replaces the password and recovery digest and revokes all old sessions. Losing both password and recovery code leaves no self-service recovery path. Neither email verification nor MFA is implemented.
- Random 256-bit session tokens and recovery codes are persisted as SHA-256 digests. Sessions expire after eight hours, with at most eight active per account. The HttpOnly, SameSite Strict cookie uses path /api and Secure on HTTPS. Local HTTP has no transport encryption. Cookies can travel to other ports on the same host. Trust the entire machine, use a dedicated browser profile and sign out when done. See [OWASP session management](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).
- Mutations require X-Artha set to 1, same-origin browser fetch metadata and matching Origin when present. Cross-origin resource sharing is disabled. Never whitelist arbitrary origins. See [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
- [AES-GCM](https://cryptography.io/en/latest/hazmat/primitives/aead/) uses a random 256-bit server key, fresh 96-bit nonce per encryption and additional authenticated data tied to the owner, dataset, purpose or saved ID. It protects CSV payloads, metadata and saved titles/plans. Backup encryption covers the whole SQLite image under a separate purpose string. Account handles, password hashes, token digests, resource identifiers, sizes and expiry metadata remain visible in the live database. Disk encryption and access controls still matter. An attacker controlling the host or possessing the key and database can recover the data.
- Keep exports, key copies, data files, WAL sidecars, logs and archives out of Git. Exported reports leave server protections. A deletion revokes future dataset access but does not erase previous exports, active responses, every freed disk block or retained backups. There is no automated account purge. Do not ingest regulated data without a reviewed retention and incident policy.

## HTTP contract

Send POST JSON with Content-Type application/json unless uploading. Use fixed Content-Length and the X-Artha header on mutations. GET /health is outside /api. Error responses contain detail. The following paths are relative to /api.

| Method and route | Input and result |
|---|---|
| GET /session | Returns user or null and enabled |
| POST /register, /login | username and password establish a session |
| POST /recover | username, new password in password and current recovery code in recovery |
| POST /logout, /logout-all | Revoke this session or every session for the account |
| GET /datasets | Public sample plus caller's uploads |
| POST /datasets | One multipart file field named file, UTF-8 CSV up to 1 MiB |
| GET /datasets/{id} | Full row count, duplicates, columns, suggestions, defaultPlan |
| GET /datasets/{id}/preview | offset, limit 1–100, optional search up to 128 characters and missing column name |
| POST /datasets/{id}/analyze | Supply a question up to 512 characters and optional previous plan, an explicit plan, or an empty object for the default |
| POST /datasets/{id}/revise | roles maps original headers to roles, creates a private copy |
| DELETE /datasets/{id} | Deletes the caller's upload and related saved plans |
| GET or POST /datasets/{id}/saved | List saved plans or create with title up to 160 characters and plan, including on the public sample when signed in |
| DELETE /datasets/{id}/saved/{saved_id} | Delete the specified saved analysis |

Example for a synthetic education upload with Subject and Score columns.

```json
{"plan":{"op":"mean","measure":"Score","group":"Subject","sort":"desc","limit":12,"filters":[]}}
```

The response includes points, calculation, canonical plan, matched and used counts, chart type, answer and notes. Inspect the calculation and source rows before using a figure. Unsupported operations should return a validation error.

## Capacity, monitoring and diagnosis

One process owns the rate counters and caches. The service uses a thread pool, up to three concurrent password jobs and four concurrent computation slots. Above 160 pending requests it can shed load with 503. Slots limit parallelism but do not cancel a running computation after browser disconnect. One process does not provide high availability.

- Per account allow up to 16 uploads and 4 MiB total, with a service cap of 256 datasets and 32 MiB. Each save is at most 8 KiB, with 64 per owner and 2,048 total. Limit accounts to 512. Leave additional space for WAL, indexes and backups.
- Identity operations are limited to 10 attempts per handle and 360 total in five minutes. Ordinary authenticated operations allow 180 requests per minute per account and visitors share a 600 per minute address bucket. These process-local controls reset on restart. Use a separate trusted ingress limiter before any public deployment.
- Collect JSON request records by route template, status, request ID, duration and pending count. Correlate X-Request-ID from the browser. Never log credentials, cookies, query strings, CSV contents or question text. Disable default access logs as shown above. Collect process CPU, RSS, free disk, backup age, 5xx rate and p95 latency externally. Proposed alerts include three consecutive failed health probes, p95 API time over three seconds for five minutes or newest verified snapshot older than 26 hours. External alerts, off-site replication and automatic service restart are not configured.
- **401 or 403** Check session expiry, local mode, loopback client, Host, Origin and X-Artha. Reauthenticate, verify the correct account and preserve access controls.
- **413, 422 or 429** Check request shape, upload size, schema, role overrides, quota and Retry-After. Reconcile the listing before retrying a timed-out write. Replaying a create can create another resource.
- **503 or unexpected 500** Use the request ID. Check database volume health, WAL size, directory permissions, key availability, lock contention and memory. Stop new traffic before a controlled restart. A health check covers process readiness and a database read when enabled. It does not verify every encrypted field.
- **Broken build, crash or unavailable API** Stop with Ctrl+C and let in-flight requests drain. Preserve the database and sidecars together. Verify the proxy target, active version, key path and environment. Restart the last verified release against a compatible database. Never roll back to a shared-table ingestion service. For suspected corruption, quarantine the original files and restore separately.
- **Backup failure** Investigate structured backup failure logs, permissions, free space, the key and archive age. A failed cycle is logged and the scheduler checks again in 15 minutes. Verify an archive manually after repair. A partially written file can delay a subsequent scheduled attempt. Do not rely on file age alone.

## Backup, restore and key rotation

The optional ARTHA_BACKUP_DIR enables a background check at startup and every 15 minutes while running. Use a dedicated empty directory per vault and key generation. A snapshot is due if no matching archive exists or the latest is at least 24 hours old. After a successful scheduled snapshot, the worker retains the latest seven matching archives, authenticating old archives before pruning. Keep manual and off-site copies separate. A stopped process cannot back up. Target a 24-hour recovery point with up to 15 minutes of scheduling delay and a one-hour manual recovery time. These are goals rather than measured guarantees.

The [SQLite Online Backup API](https://www.sqlite.org/backup.html) produces a consistent memory snapshot. The job removes sessions, checks integrity and foreign keys, serializes, encrypts and authenticates the written archive. Backup creation temporarily needs memory for several copies of the database. A manual backup requires the existing ARTHA_DATABASE and ARTHA_KEY_FILE. Use absolute paths and pre-create private directories. For example, from the repository root in an activated environment.

```powershell
$archive = python -m backend.recovery backup "F:\ArthaManual"
if ($LASTEXITCODE -ne 0) { throw "Backup failed" }
python -m backend.recovery restore $archive "D:\ArthaDrill\verified.sqlite3"
```

1. Verify the archive with its matching key. Restore always targets a fresh path, with no SQLite sidecars present. Never point a drill at the active database. The service authenticates the archive before writing, verifies the database and clears sessions.
2. In a separate shell, set the local variables above using the restored database and matching key, leave ARTHA_BACKUP_DIR unset and run a second loopback instance on another port. Check health, sign in again, inspect a private dataset and recompute a saved result. Confirm another owner cannot list or read the dataset. Record the archive, hashes, completion time and observed recovery point privately.
3. For key rotation, stop writes, create a final backup and use a new destination and a new absolute key path. For example, run `python -m backend.recovery restore $archive "D:\ArthaDrill\rotated.sqlite3" --rotate-to "E:\ArthaKeys\next.key"`. The command re-encrypts live fields in one transaction on the restored copy. Rehearse verification with the new key. Switch database and key together, choose a fresh backup folder and verify a new backup. Retain old key material separately for authorized restoration of historical archives until their retention expires. Rotation cannot protect copies already exposed.
4. After a verified cutover, restore traffic and monitor errors. If verification fails, keep the old service stopped, preserve both copies and investigate. Restoring an earlier snapshot can revive old credentials, recovery codes and deleted records. Reconcile revocations, deletions and data loss before allowing access.

The disposable test `python -m unittest tests.test_workspace.WorkspaceTests.test_restart_automated_backup_restore_and_rotation -v` exercises a scheduled snapshot cycle, restart, isolated restoration after deletion, wrong-key rejection, key rotation, a fresh authenticated session, the original calculation and saved plan, and rejection of a corrupted archive. It does not demonstrate off-site recovery, a 24-hour live scheduler cycle or a production failover.
