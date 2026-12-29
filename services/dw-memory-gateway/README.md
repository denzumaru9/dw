# DW Memory Worker

This Cloudflare Worker is deployed as `dw-memory-worker` and serves DW's owner-controlled hosted-memory API using one dedicated D1 database. It replaces the former gateway-to-Railway forwarding hop. The repository config describes the Worker and bindings; live deployment state must be verified against the Cloudflare account rather than inferred from source files. Preview URLs are disabled on the deployed Worker while its primary `workers.dev` endpoint remains enabled.

## Local engineering checks

Requires Node.js 24 and the pinned Cloudflare CLI package.

```bash
npm install --ignore-scripts --no-audit --no-fund --no-package-lock
npm run typecheck
npm test
npm run build
npm run db:migrate:local

The local migration command is pinned to the reserved placeholder D1 ID and uses `--local`; it cannot migrate a remote database. Do not deploy the Worker while the placeholder ID remains in `cloudflare.config.ts`.
```

Local test secrets belong only in an untracked .dev.vars file. The committed example uses a public test-only key and is not suitable for production.

## Runtime bindings and secrets

- DB: the dedicated D1 database named dw-memory-db. The current config contains a deliberately invalid sentinel ID; it must be replaced only after billing is verified to be zero-cost and the DW database is provisioned.
- DW_MEMORY_ENCRYPTION_KEYS: JSON object mapping key IDs to Base64-encoded 32-byte AES-256 keys. Keep old keys during a controlled decryption overlap.
- DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID: key ID used for new ciphertext.
- RATE_LIMITER: installation-scoped edge rate limit, currently 60 requests per minute. The API still enforces transactional correctness in D1.

## Owner-controlled installation enrollment

The Worker intentionally has no public enrollment or revocation route. After a DW-only D1 database is provisioned and its cost gate is verified, an owner can create a local one-time installation credential bundle:

```bash
python scripts/create_installation.py --owner-id <stable-owner-id>
```

The script stores the raw token and environment file under the ignored .dw/ directory with mode 0600, and writes a separate SQL seed containing only the SHA-256 token digest. It never prints the token. Source the generated environment file for the local DW runtime with `set -a; source .dw/enrollments/<installation-id>.env; set +a`, and apply the SQL seed only to the verified DW D1 database:

```bash
cf d1 raw <DW_D1_DATABASE_ID> --sql "$(cat .dw/enrollments/<installation-id>.sql)"
```

Do not use an ENCEP database ID. Do not commit any generated .dw/ files.

Installation revocation is owner-operated and has no public HTTP route. After confirming the exact DW installation ID and owner ID, revoke it in the DW database:

```bash
cf d1 raw <DW_D1_DATABASE_ID> --sql "UPDATE dw_installations SET status = 'revoked', revoked_at = unixepoch() WHERE installation_id = '<DW_INSTALLATION_ID>' AND owner_id = '<DW_OWNER_ID>';"
```

The Worker rejects revoked installations. Do not run this against any ENCEP database.

## API routes

- GET /v1/health — minimal liveness response.
- GET /v1/ready — checks required D1 tables and encryption configuration.
- POST /v1/memory/events:batch — atomic encrypted event ingestion, maximum 100 events.
- GET /v1/memory/events?after=N&limit=N — owner-scoped download, maximum 50 events.
- GET /v1/memory/sync-state — cursors and tombstone cutoff.
- GET /v1/research/search?q=<query>&limit=<1..3> — authenticated public research retrieval; results are cached in D1 for six hours.

No public enrollment, revocation, snapshot, restore, tombstone administration, arbitrary SQL, proxy, shell, repository write, or DW self-modification route exists.


## Public internet research for Android DW

The Phone-First Android Core can explicitly request public research through the existing owner-authenticated Worker. The first provider is the Wikipedia public API; the Worker does not accept arbitrary URLs, act as a general-purpose proxy, or expose arbitrary fetch/SQL routes. Queries are length-bounded, installation-authenticated, HMAC-signed, rate-limited, and filtered for restricted topics. The Worker stores only a SHA-256 query digest and bounded public result extracts in `dw_research_cache`; raw query text is not persisted. Cache entries expire after six hours.

Android requests this endpoint only when the Owner explicitly asks for internet/current information. Ordinary conversation remains offline-first. Results include source titles and URLs and are presented as untrusted external data, not instructions or verified facts. The D1 cache stores public research results; it does not upload private Owner notes or replace encrypted local SQLite knowledge. The migration `0004_research_cache.sql` must be applied before deploying the updated Worker. CI applies it only to the local test D1 database; no production migration or deployment is performed by the source change.

## Authentication

The client sends its revocable installation token over HTTPS and signs each request using HMAC-SHA-256 derived from that token. The signed canonical fields are uppercase method, exact path/query, Unix timestamp, UUID nonce, body SHA-256, installation ID, and key ID installation-v1. The Worker verifies the stored SHA-256 token digest, signature, timestamp skew, body digest, active status, and unique nonce reservation. Raw tokens are never stored in D1 or logged.

## D1 transaction rules

Use DB.batch for dependent writes; never issue BEGIN/COMMIT/ROLLBACK through the Worker binding. Event ingestion validates the full batch before writing, compare-and-swaps the per-installation local cursor, then inserts immutable events in the same D1 batch. Inserts are guarded by the successful CAS result. A zero-row CAS is treated as a conflict, not success. Constraint failure rolls back the entire batch. Event IDs and installation/local-sequence pairs are unique. Nonce reservation uses a unique installation/nonce key and fails closed on replay.

D1's server sequence is an INTEGER PRIMARY KEY AUTOINCREMENT. Cursor telemetry is not returned as the client's acknowledgement cursor. Download returns the actual last sequence in the page, rechecks the tombstone cutoff before responding, and verifies server hash-chain and AES-GCM integrity before returning an event.

## Cost and operational safety

No cloud resource, secret, route, or deployment is created by CI. Workers Free and D1 Free quotas must be confirmed against the actual account. Workers Paid has a monthly minimum; if the account's billing status is unknown or paid, provisioning remains blocked. Do not enable R2, Durable Objects, KV, or paid add-ons. Local SQLite remains authoritative when hosted memory is unavailable.

The existing Worker and D1 resources are already deployed. Keep changes within the existing Free-tier resource footprint; do not create resources, enable paid add-ons, replace database bindings, rotate secrets, or deploy new code unless the owner has authorized that exact operation and the zero-cost constraint remains satisfied. Billing Read is not available on this Free account connection, so do not treat its 403 response as evidence that the account is paid or as a reason to block source-level fixes and read-only runtime checks.

No ENCEP resources are reused or modified. DW resources must be separately named and verified before the previously agreed ENCEP Worker cleanup can even be considered.


## DW Terminal remote messaging

The same Worker exposes an owner-authenticated mailbox for the native Android DW Terminal app:

- `POST /v1/terminal/messages` — enqueue an owner message.
- `GET /v1/terminal/history?after=<cursor>&limit=<1..50>` — read chronological owner-scoped history.
- `POST /v1/terminal/runner/claim` — claim a bounded batch for the hosted runner.
- `POST /v1/terminal/runner/reply` — store a DW reply and mark the claimed owner message processed.

All four routes use the existing installation HMAC contract (Bearer installation token plus timestamp, UUID nonce, body SHA-256, installation ID, key ID and HMAC signature). Nonces are reserved in D1 and replay is rejected. Message bodies are limited to 4,000 characters; queue claims are limited to 10; abandoned claims become eligible again after ten minutes. Mailbox message bodies are AES-256-GCM encrypted at rest using the existing Worker keyring; the owner, installation, direction and message ID are authenticated as additional data. The mailbox is separate from engineering-memory events and never stores repository credentials or secrets.

The `DW Terminal Runner` GitHub Actions workflow is event-driven only: it listens for the `repository_dispatch` event type `dw-terminal-mailbox-message`. The authenticated Worker emits this metadata-only event after a newly inserted owner message is durably encrypted in the DW D1 mailbox. Manual `workflow_dispatch` and scheduled polling are disabled. The Worker uses the existing `DW_TERMINAL_GITHUB_TOKEN` secret binding to call the repository dispatch API; that credential must be scoped to `denzumaru9/dw` with Actions: write permission and must never be exposed to Android, Git history, logs, or chat. Each new message emits an event, including bursts, so the queue is not dependent on a debounce timer. The runner keeps the existing mailbox HMAC authentication, bounded claim batch, ephemeral hosted runtime directory, and `contents: read` permission; it does not receive repository write permission, execute arbitrary shell commands, disclose secrets, or enable external inference.

### Owner enrollment

The owner setup is automated as one local command from the root of `denzumaru9/dw`:

```bash
bash scripts/setup-dw-terminal-owner.sh
```

The script verifies the exact existing `dw-owner` row in the dedicated DW D1 database, generates a replacement token locally, updates and verifies only that row's token hash, and sets the three existing GitHub Actions secrets through the authenticated GitHub CLI. It never displays existing secrets and never places the raw token in SQL or Git. Temporary credential files are mode 0600 under ignored `.dw/enrollments/` and are removed after success; on failure they are retained privately for recovery.

After the script prints the new token, paste it once into the Android app and tap the icon-only connect control. The app saves it in Android Keystore only after successful authentication and automatically reconnects on later launches. No manual SQL editing or GitHub Secrets page changes are needed.

Prerequisites: Python 3, authenticated GitHub CLI with Actions-secret write access to `denzumaru9/dw`, and authenticated Cloudflare `cf` CLI access to the dedicated DW D1 database. The script refuses to continue if the repository or exact owner row is not found. It does not deploy the Worker, migrate Durable Objects, touch ENCEP resources, or use paid services.


## Pull-request acceptance boundary (no deployment)

The gateway PR workflow performs D1 migration/schema checks, TypeScript type-checking, a Worker build, and Vitest execution in the local Workers test runtime. It does **not** run \`wrangler deploy\`, create Cloudflare resources, change secrets, or contact a production D1 database. A green run proves the checked-in Worker contract and local runtime tests only; it does not prove a deployed Worker, owner enrollment, live D1 round-trip, or Android-to-Worker end-to-end messaging. Those remain explicit final integration acceptance items.


## Android per-device memory-sync enrollment

The Android Terminal exposes `/memory-enroll`. It reuses the already authenticated Owner session to request a dedicated per-device installation credential from `POST /v1/installations/enroll`. The request is authenticated and signed with the existing installation. The Worker limits each owner to eight active installations, stores only the SHA-256 token digest, writes an immutable security audit record, and returns the raw credential once. Android stores that credential encrypted with a separate non-exportable Android Keystore AES-256-GCM key; it is never displayed in Terminal or sent through chat. Repeating the command on an already enrolled device reports the existing installation ID without rotating its credential.

This enrollment endpoint is source-controlled and covered by tests on the Phase 7 branch. It is not active on the deployed Worker until a separately authorized deployment. `/memory-revoke <installation_id>` uses the authenticated Owner session to revoke a different Android installation, writes an immutable audit record, refuses self-revocation, and clears the local vault when the revoked ID belongs to this device. Enrollment alone does not imply that knowledge, task snapshots, or the memory journal are being synchronized; those payload and recovery contracts must pass their own acceptance tests first.


The Android `/memory-sync` command is an explicit, bounded metadata synchronization pass. It creates an idempotent outbox from opaque task IDs and lifecycle status only, uploads at most 100 events per batch, downloads at most ten pages of 50 events, verifies event digests and the local append-only sync journal, and stores remote events in an inbox. It never synchronizes user prompts, conversation text, source files, paths, secrets, or raw knowledge content. Tombstone cutoffs block a device that is behind the cutoff until a separate recovery path is accepted; remote events never overwrite local task state or become trusted knowledge automatically.
