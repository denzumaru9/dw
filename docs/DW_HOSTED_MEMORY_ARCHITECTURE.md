# DW Hosted Memory — Architecture & Security Design

**Status:** Owner-approved design; local sync/outbox/merge/CLI, gateway authentication, PostgreSQL schema, encryption, event API, internal snapshots, integrity checkpoints, tombstones, and owner-confirmed local tombstone reconciliation are implemented; cross-layer integration and CI validation are complete for the current source baseline; cloud resources, production secrets, encrypted backup provider, and deployment remain unprovisioned pending explicit owner approval.  
**Repository baseline:** `a0e9dca10bae066fe16a4641577949cfeb20d6d9`  
**Owner approval:** Technical architecture approved on 2026-12-21

## 1. Purpose

Provide DW with durable memory continuity across separate runs and machines without mixing its records, credentials, runtime, or deployment lifecycle with ENCEP. Local SQLite remains available for offline operation. The hosted store is a DW-only service and is not a mechanism for DW to modify its own source code.

## 2. Non-negotiable boundaries

1. DW runtime may inspect and diagnose its own repository, but must never generate, apply, approve, commit, or push changes to its own code, policies, identity, security controls, CI, tests, or documentation.
2. This service stores engineering-memory records only. It does not grant repository, shell, deployment, or self-modification permissions.
3. Do not reuse or mutate ENCEP Workers, Railway projects/services, Redis, PostgreSQL databases, workflows, artifact stores, secrets, or hostnames.
4. Keep `denzumaru9/dw` public during development. Do not commit memory, database files, tokens, encryption keys, or private records to the repository. Repository privatization is a readiness action, not a prerequisite for ordinary engineering.
5. No paid resource, upgrade, deployment, public endpoint activation, or cost-bearing provisioning without separate explicit owner approval.
6. No GitHub Actions Artifacts, public branch snapshots, or plaintext SQLite snapshots as hosted memory transport.
7. Fail closed on missing authentication, invalid signatures, stale timestamps, replayed nonces, malformed records, integrity failures, quota exhaustion, or ambiguous conflict resolution.

## 3. Dedicated resource topology

| Layer | Dedicated resource | Responsibility |
|---|---|---|
| Local | Existing DW SQLite journal | Offline cache, durable local writes, pending-sync outbox |
| Edge | Cloudflare Worker `dw-memory-gateway` | Client authentication, request limits, schema/size checks, request signing, routing |
| API | Railway service `dw-memory-service` | Authenticated memory API, validation, idempotency, event sequencing, sync orchestration |
| Storage | Railway PostgreSQL `dw-memory-postgres` | DW-only durable event log, snapshots, cursors, integrity checkpoints |

Create a new Railway project named `DW-memory` (or a unique DW-only equivalent if unavailable). Do not place these resources in `ENCEP-staging`. The API and database are separate services in that project. Do not add Redis initially.

The Worker calls the Railway API over HTTPS. Do not assume Cloudflare Workers can directly reach Railway's private service network. The Railway database remains private and is reachable only by the Railway API over Railway internal networking. The API's HTTPS ingress is protected by a separate Worker-to-service authentication secret and must not expose database credentials or administrative operations.

No custom domain is assumed. Use provider-generated hostnames until the owner configures a domain. Never invent or silently attach a hostname.

## 4. Trust boundaries and request path

### Client to Cloudflare Worker

- Each DW installation receives a unique revocable installation credential.
- The Worker authenticates the installation using an owner-managed Cloudflare secret registry containing SHA-256 token hashes only; raw installation tokens are never stored.
- The Worker enforces method/path allowlists, body-size limits, per-installation rate limits, event schema versions, and installation-ID binding on uploads.
- The Worker does not accept arbitrary upstream URLs, SQL, file paths, code patches, or general-purpose proxy instructions.
- The Worker forwards only the three approved memory routes and signs the canonical request for the Railway API. PostgreSQL remains authoritative for active/revoked installation status, which the API rechecks before persistence.

### Cloudflare Worker to Railway API

- HTTPS only.
- A dedicated Worker-to-service secret is held in Cloudflare and Railway secret stores, separate from installation credentials.
- Sign uppercase method, exact path/query, timestamp, nonce, body digest, installation ID, and key identifier with HMAC-SHA-256. The API validates signature, timestamp tolerance, nonce uniqueness, and body digest before processing.
- The Worker generates a fresh UUID nonce. The API atomically reserves `(installation_id, nonce)` in PostgreSQL; this avoids adding a separate Cloudflare Durable Object/KV replay store.
- Rotate keys with a bounded overlap window; support explicit revocation.
- The Railway API rejects requests that do not carry the expected signed gateway identity.
- Redact credentials, signatures, memory payloads, and personal data from logs.

### Railway API to PostgreSQL

- Use Railway internal database connectivity; do not expose PostgreSQL publicly.
- Least-privilege database role: only required schema/table operations; no superuser.
- Parameterized SQL only. Transactions protect idempotency, sequence allocation, event insertion, cursor updates, and snapshot writes.
- Database credentials are Railway service variables, not repository secrets or client-visible values.

## 5. Data model

All tables live in a DW-only database. Names below are logical contracts; exact SQL types and migrations are specified during implementation.

### `dw_memory_events`

Append-only event records:
- `event_id`: globally unique UUID generated by the client.
- `installation_id`: registered DW installation.
- `local_sequence`: monotonically increasing sequence per installation.
- `server_sequence`: monotonically increasing server-assigned sequence.
- `event_type` and `schema_version`.
- `created_at` (client metadata) and `received_at` (server timestamp).
- `payload_ciphertext`, `encryption_key_id`, and `payload_digest`.
- `previous_event_digest` and `event_digest`.
- Unique constraints on `event_id` and (`installation_id`, `local_sequence`).

Events are immutable. A repeated event ID with the same digest is an idempotent retry; the same ID with a different digest is a hard conflict and must be rejected and audited.

### `dw_memory_snapshots`

Versioned compact materializations: snapshot ID, installation ID, schema version, covered server sequence, encrypted payload, digest, and creation time. Snapshots are derived from accepted events and never replace event history. Promotion uses compare-and-swap on the expected prior version.

### `dw_sync_cursors`

Per-installation upload/download progress: installation ID, last accepted local sequence, last delivered server sequence, cursor version, and update time. Cursor changes occur in the same transaction as the corresponding event batch.

### `dw_gateway_nonces`

Replay-protection records: installation ID, gateway key ID, nonce UUID, issued timestamp, and expiry. A unique constraint on `(installation_id, nonce)` prevents replay. The API validates the signed timestamp window and inserts the nonce in the same transaction boundary before processing memory data.

### `dw_integrity_checkpoints`

Periodic hash-linked checkpoints: checkpoint ID, sequence range, event-chain digest, algorithm/version, and creation time. Checkpoints help detect truncation or tampering; they do not replace event-level verification.

### Snapshot heads and tombstones

`dw_snapshot_heads` is a mutable compare-and-swap pointer to an immutable, versioned encrypted snapshot. Snapshot promotion requires an expected version and a verified event-chain coverage point. Snapshot creation and restore remain internal service operations and are not exposed through the initial Worker route allowlist. `dw_memory_tombstones` is append-only metadata for owner-authorized logical deletion cutoffs; it does not rewrite or physically delete event history. Sync responses disclose the cutoff so clients can reconcile local materializations, and the server never re-delivers events at or below it.

A minimal `dw_installations` registry stores status, installation credential hash/key ID, creation/revocation times, and last-seen time. The Worker secret registry is an edge allowlist snapshot containing token hashes and active/revoked state; the PostgreSQL registry remains authoritative. An audit table stores security metadata only, never raw memory content.

## 6. Encryption and integrity

- TLS protects data in transit.
- Use application-layer authenticated encryption (AES-256-GCM) for stored event and snapshot payloads. Nonces must be unique per key; store a key ID with each ciphertext.
- Encryption keys live only in Railway secrets. The Worker does not need the database encryption key.
- Plan key rotation and re-encryption without losing historical readability. Never log or return keys.
- Hash canonicalized event envelopes with SHA-256 and link each event to its predecessor for that installation. Verify chain continuity before replay or materialization.
- Hashes detect tampering; they are not a substitute for encryption or authentication.
- Backups must be encrypted by the provider and restore-tested before production readiness.

## 7. Synchronization contract

1. Local SQLite commits each event durably before placing it in the outbound sync queue.
2. Sync uploads bounded batches with stable event IDs and local sequence numbers.
3. The server validates each record and inserts the batch transactionally. Retries are safe through idempotency.
4. The server returns accepted IDs, server sequence range, and the next upload cursor.
5. The client reads the owner tombstone cutoff before synchronization. If it advances beyond the locally confirmed cutoff, sync blocks before applying downloaded pages. The owner must explicitly confirm the exact authenticated cutoff with `memory-sync reconcile-tombstone --confirm-cutoff N`; the local client logically invalidates affected sync records, advances its cursor transactionally, and preserves append-only history.
6. The client downloads events after its reconciled server cursor and applies them transactionally to its local journal/materialized view. Every download page rechecks the cutoff to detect changes during a sync pass.
7. The client acknowledges a download cursor only after local commit.
8. A network interruption leaves unsent events queued locally; retry uses the same event IDs.
9. A schema version the client cannot understand is quarantined and reported; it is never silently discarded.

Do not use last-write-wins based only on wall-clock timestamps. Events are immutable. The local merger orders events within one installation by local sequence, applies only explicit deterministic reducers, and surfaces differing cross-installation values as conflicts unless explicit causal references are later modeled. It never uses client wall-clock timestamps to choose a winner. Never destructively overwrite an event or silently drop an installation's history.

SQLite remains usable offline. A fresh installation must authenticate and register before downloading memory. Restore verifies event digests, chain continuity, schema versions, and snapshot coverage before using restored records. If integrity checks fail, stop applying remote state, preserve the local database, and report a blocked recovery result. Local data is not deleted merely because a remote restore succeeds.

## 8. API surface (versioned)

- Installation enrollment and revocation are owner-controlled procedures and are not exposed through the ordinary gateway route allowlist.
- `POST /v1/memory/events:batch`: append idempotent event batch.
- `GET /v1/memory/events?after=<server_sequence>&limit=<bounded>`: fetch a bounded event page.
- `GET /v1/memory/sync-state`: read cursors and schema compatibility.
- Snapshot endpoints remain internal/disabled until a separate implementation and security review; they are not part of the initial Worker route allowlist.
- `GET /v1/health`: minimal liveness response; `GET /v1/ready`: readiness check. Neither exposes secrets, DB URLs, or memory content.

No arbitrary query, file upload, SQL, code execution, general-purpose proxy, or DW self-modification API is permitted. Registration, credential revocation, backup restore, and administrative operations require owner-controlled credentials and are not exposed as ordinary installation actions.

## 9. Availability, limits, and observability

Bound request body, event count, event size, page size, and per-installation request rate. Apply database statement and transaction timeouts. Use bounded retries with exponential backoff and jitter on transient failures; do not retry authorization, schema, integrity, or conflict errors as transient.

Metrics include request counts/latency/status, accepted/rejected event counts, queue depth, sync lag, DB connection saturation, integrity failures, and backup age. Do not label metrics with sensitive payload values. Define retention and deletion semantics before production use. Owner-directed deletion must create an auditable tombstone and must not be bypassed by replaying old events.

## 10. Cost and deployment gates

Inspect Railway plan, resource pricing, quotas, and expected storage/egress before provisioning. Prefer the smallest viable PostgreSQL and service configuration. Do not provision paid resources, trigger deployment, upgrade plans, enable paid add-ons, add Redis, create extra environments, or activate a public route without separate explicit owner approval after costs are disclosed.

Development may use local containers and synthetic test data; never use real user memory in test fixtures. Keep the repository public until operational readiness is formally declared. Privatization is a later readiness checklist item, not part of this implementation.

## 11. Delivery and acceptance gates

### Architecture and isolation
- No resource names, credentials, tables, logs, or data are shared with ENCEP.
- Cloudflare Worker routes only to the dedicated Railway DW API.
- PostgreSQL is not publicly reachable.
- DW repository remains public during development.

### Security
- Missing, invalid, expired, revoked, and replayed credentials are rejected.
- HMAC signature, timestamp, nonce, and body digest are verified.
- Cross-installation access is denied.
- No secrets or memory payloads appear in logs, errors, CI output, or repository history.
- The API has no code-execution, patch-application, repository-write, or self-modification capability.

### Data correctness
- Duplicate event retry is idempotent; same event ID with different content is rejected.
- Transaction interruption does not advance a cursor without persisting its events.
- Concurrent events are retained without timestamp-based data loss.
- Restore validates chain and snapshot consistency.
- Offline queue resumes after reconnect without duplicate logical events.

### Operational readiness
- Backups and restore are verified.
- Key rotation and revocation are exercised.
- Cost and resource limits are documented.
- Independent security review and owner acceptance are recorded.
- Repository privatization occurs only at the operational-readiness transition, not earlier.

## 12. Explicit non-goals

- Replacing DW's local SQLite journal immediately.
- Sharing memory with ENCEP or other projects.
- Using GitHub artifacts or public Git branches as memory storage.
- Adding Redis before measured need.
- Giving DW permission to modify itself.
- Automatic infrastructure provisioning, deployment, paid upgrades, or repository privatization.
