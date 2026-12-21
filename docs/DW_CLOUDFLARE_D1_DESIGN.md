# DW Hosted Memory — Cloudflare Workers + D1 Design

Status: implementation design accepted for execution on 2026-12-21. Cost invariant: Rp0 / USD 0. If the account plan or billing state cannot be verified as free, provisioning is blocked.

## Audit findings

The existing hosted-memory implementation is a narrow FastAPI service backed by PostgreSQL. It provides installation-scoped event ingestion/download, SHA-256 installation-token digests, HMAC-SHA-256 request signing, timestamp validation, UUID nonce replay prevention, AES-256-GCM payload encryption, immutable event/snapshot/checkpoint/audit records, idempotent event IDs, contiguous local sequence numbers, server sequence allocation, hash-chain verification, sync cursors, owner tombstone cutoffs, and explicit owner-confirmed local tombstone reconciliation.

The public API contract is POST /v1/memory/events:batch, GET /v1/memory/events, GET /v1/memory/sync-state, GET /v1/health, and GET /v1/ready. Snapshot, enrollment, revocation, tombstone administration, and restore are not public routes. The local SQLite client caps uploads at 100 events and downloads at 50, limits request/response sizes to 1 MiB, uses bounded retries, rejects redirects, and fails closed on integrity or tombstone mismatch.

The PostgreSQL implementation relies on transactions and row locks; replacing SQL types alone would not preserve its concurrency guarantees.

## Target topology

One Worker named dw-memory-worker and one D1 database named dw-memory-db, connected by a DB binding. The Worker becomes the memory API itself. No Railway, PostgreSQL, Redis, KV, Durable Objects, R2, Pages, or paid add-ons are part of the initial topology. No ENCEP Worker, database, secret, hostname, or configuration is reused.

## Authentication contract

The local client continues to hold an owner-issued installation token and sends it only over HTTPS. The Worker hashes the token with SHA-256 and compares it to the stored digest using a constant-time comparison. The client also signs the canonical request using HMAC-SHA-256 with the installation token as its per-installation key. Canonical material is newline-separated: uppercase method, exact path plus query, Unix timestamp, UUID nonce, SHA-256 body digest, installation ID, and key ID. The Worker checks timestamp skew, body digest, signature, active installation status, and atomically reserves the nonce. Token rotation remains owner-controlled by revoking the old installation and enrolling a replacement. No public enrollment or revocation route is added.

This consolidates the gateway and FastAPI service: the global Worker-to-FastAPI HMAC keyring is removed because there is no upstream service. The installation token remains revocable and is never stored in plaintext.

## D1 schema and atomic strategy

D1 uses SQLite-compatible tables, integer timestamps, BLOB ciphertext/nonces, integer server sequence keys, foreign keys, unique constraints, and append-only triggers. Event IDs, installation/local-sequence pairs, and installation/nonce pairs are unique. Cursor and snapshot-head rows are mutable only through narrow guarded updates.

D1 does not expose interactive BEGIN/COMMIT through the Worker binding. Dependent writes use DB.batch([...]), which Cloudflare documents as an ordered SQLite transaction that rolls back the batch if a statement fails. Transaction-control SQL must not appear inside a batch.

For compare-and-swap, use a single conditional UPDATE ... WHERE expected_value = ? RETURNING ... or a guarded insert/update. A zero-row update is not itself a batch error, so application code must inspect its result. The migration and Worker readiness path also verify a version fingerprint so a partially applied or mismatched schema cannot serve traffic. Event ingestion reads the current cursor and predecessor digest, validates the entire batch, then submits one batch containing a cursor CAS and event inserts guarded by the cursor now equaling the expected new sequence and by active installation ownership. If the CAS changes zero rows, guarded inserts write zero rows and the API returns a conflict. If an insert violates a unique/check/foreign-key constraint, D1 rolls back the entire batch. Concurrent writers that read the same old cursor cannot both win the CAS. Duplicate IDs are accepted only when owner, installation, and digest match; a race is re-read after a unique conflict.

Nonce reservation uses a unique installation/nonce key and a guarded INSERT ... SELECT ... WHERE installation is active ON CONFLICT DO NOTHING RETURNING. A replay is rejected when no row is returned. Expired nonce cleanup is bounded to 100 rows per authenticated request. Successful event batches and internal owner maintenance operations append audit rows; ordinary reads do not write per-request audit rows, keeping D1 write consumption within the Free-tier daily ceiling. The D1 migration writes a schema-version fingerprint, and readiness verifies the expected version, tables, and immutability triggers.

The persisted download cursor is telemetry only. The API returns the cursor for the actual page so lost-acknowledgement retries cannot skip events. Every page rechecks the owner tombstone cutoff.

The Worker applies an approximate pre-authentication rate limit keyed by a hash of the submitted installation ID, then a second per-installation limit after authentication. Readiness probes use a separate public bucket; the Worker does not rate-limit by IP because mobile networks and proxies can place unrelated users behind one address. Cloudflare's Rate Limiting API is approximate and location-local, not a strict global quota or security boundary. The Worker configuration reserves numeric namespace ID `84621379`; a read-only check found no rate-limit bindings on either existing ENCEP Worker, so no rate-limit namespace is shared. Health liveness is constant-time and does not query D1. D1 Free's 100,000 row-write daily ceiling is a stricter practical bound than Worker requests: each authenticated request reserves a nonce, and event/maintenance operations add more writes. The Free per-database storage limit is 500 MB (with 5 GB total account storage), which matters because event, snapshot, checkpoint, tombstone, and audit history is append-only; there is no automatic physical compaction. Workers Free also has a 10 ms CPU limit per request. Capacity at maximum batch size remains unbenchmarked because optional capability/performance testing is disabled. If D1 limits are reached, hosted sync must fail closed while local SQLite continues to operate.

## Local SQLite compatibility

Keep the local append-only journal, outbox, tombstone reconciliation tables, and owner confirmation command. Update only HTTP signing and endpoint handling. Preserve upload limit 100, download limit 50, 1 MiB bounds, bounded retries, no redirect following, exact response validation, no credential persistence/logging, and fail-closed behavior. No silent fallback to the old FastAPI API is allowed after the new contract is enabled.

## Backup and recovery

Cloudflare D1 Time Travel is always enabled and, on Workers Free, supports point-in-time restore for the previous 7 days with no additional charge. It is sufficient for short-window operational recovery only if the owner accepts a 7-day retention window. It is not an independent off-provider backup. Restoring is destructive and overwrites the D1 database in place; preserve the previous bookmark, stop sync traffic, confirm the target database identity, and keep local SQLite intact before any restore. Verify the created database uses D1's production storage backend, because legacy alpha databases do not support the same Time Travel API.

Do not enable R2, Workflows, or a paid backup provider. D1 exports may be used only as an owner-initiated encrypted/offline export if a safe private destination is available; do not store dumps in this public repository or public CI artifacts. The current workflow does not yet provide independent long-term encrypted backup. If the owner requires retention beyond 7 days or an independent backup, hosted memory remains non-production until a genuinely zero-cost private destination and restore procedure are approved. Local SQLite remains authoritative and must never be erased by a hosted restore.

## Cost gate and provisioning

Cloudflare's current public pricing documents Workers Free at 100,000 requests/day and D1 Free at 5 GB total storage, 5 million rows read/day, and 100,000 rows written/day. Free-tier quota exhaustion blocks further usage until reset rather than silently converting the account to paid usage. Workers Paid has a USD 5 monthly minimum. These limits are usage caps, not proof that this particular account is on Free; a pre-existing paid plan or add-on could still create charges. The connected Cloudflare authorization can list Workers and D1 but lacks Billing Read: attempts to read billing profile and subscriptions return HTTP 403 requiring billing:read. Account plan and billing state are therefore unverified. Do not create Worker/D1 resources, enable products, change subscriptions, write secrets, or deploy until the billing gate is verifiably zero-cost.

## ENCEP separation and retirement

The account currently contains Workers named encep and encep-auth-staging and no D1 databases. No DW resources exist. Do not modify either ENCEP Worker. After DW Worker and D1 exist under the zero-cost gate, verify names, bindings, routes, secrets, storage, logs, and deployment configuration, and prove DW operates without ENCEP dependencies. Only then may the two named ENCEP Workers be considered for deletion. This does not authorize deleting the account, zones, DNS, data, or other resources.

## Delivery gates

1. Port auth, encryption, event ingestion/download, sync-state, health, and readiness to Worker.
2. Port the complete PostgreSQL schema, including snapshots, checkpoints, tombstones, and immutable audit behavior.
3. Update local SQLite client signing while preserving sync guarantees.
4. Add Worker/D1 unit and integration tests using a local Workers runtime; keep manual capability/benchmark assessments disabled until the owner says uji.
5. Add CI for strict type-check, Worker build, local D1 migration/schema checks, API contract tests, and existing DW validation.
6. Review backup, security, isolation, and Free-tier limits.
7. Provision only after billing and zero-cost gates are verified.
8. Verify DW isolation and operational acceptance.
9. Only then evaluate deletion of the two named ENCEP Workers.

## Non-goals

No DW self-modification endpoint, public enrollment/revocation/tombstone/snapshot/restore route, automatic production migration, traffic switch, paid upgrade, repository privatization, or shared ENCEP data/secrets/resources.
