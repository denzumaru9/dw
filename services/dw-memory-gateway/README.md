# DW Memory Worker

This Cloudflare Worker directly serves DW's owner-controlled hosted-memory API using one dedicated D1 database. It replaces the former gateway-to-Railway forwarding hop. The package remains source-only until the zero-cost account gate and explicit provisioning steps are complete.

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

No public enrollment, revocation, snapshot, restore, tombstone administration, arbitrary SQL, proxy, shell, repository write, or DW self-modification route exists.

## Authentication

The client sends its revocable installation token over HTTPS and signs each request using HMAC-SHA-256 derived from that token. The signed canonical fields are uppercase method, exact path/query, Unix timestamp, UUID nonce, body SHA-256, installation ID, and key ID installation-v1. The Worker verifies the stored SHA-256 token digest, signature, timestamp skew, body digest, active status, and unique nonce reservation. Raw tokens are never stored in D1 or logged.

## D1 transaction rules

Use DB.batch for dependent writes; never issue BEGIN/COMMIT/ROLLBACK through the Worker binding. Event ingestion validates the full batch before writing, compare-and-swaps the per-installation local cursor, then inserts immutable events in the same D1 batch. Inserts are guarded by the successful CAS result. A zero-row CAS is treated as a conflict, not success. Constraint failure rolls back the entire batch. Event IDs and installation/local-sequence pairs are unique. Nonce reservation uses a unique installation/nonce key and fails closed on replay.

D1's server sequence is an INTEGER PRIMARY KEY AUTOINCREMENT. Cursor telemetry is not returned as the client's acknowledgement cursor. Download returns the actual last sequence in the page, rechecks the tombstone cutoff before responding, and verifies server hash-chain and AES-GCM integrity before returning an event.

## Cost and operational safety

No cloud resource, secret, route, or deployment is created by CI. Workers Free and D1 Free quotas must be confirmed against the actual account. Workers Paid has a monthly minimum; if the account's billing status is unknown or paid, provisioning remains blocked. Do not enable R2, Durable Objects, KV, or paid add-ons. Local SQLite remains authoritative when hosted memory is unavailable.

The current Cloudflare connector lacks Billing Read permission, so account plan and billing status are not verified. Do not replace the sentinel D1 ID, create resources, set production secrets, or deploy until the zero-cost gate is satisfied.

No ENCEP resources are reused or modified. DW resources must be separately named and verified before the previously agreed ENCEP Worker cleanup can even be considered.
