# DW Hosted Memory Architecture

**Current target:** Cloudflare Workers + D1.  
**Status:** implementation and routine CI validation complete in PR #19; not provisioned or production-ready.  
**Cost ceiling:** Rp0 / USD 0.  
**Detailed design:** [DW_CLOUDFLARE_D1_DESIGN.md](DW_CLOUDFLARE_D1_DESIGN.md).

## System boundaries

DW remains local-first. Local SQLite is authoritative and must continue to operate when hosted memory is unavailable. The hosted service is a synchronized encrypted replica, not a dependency required for DW to start.

Target deployment consists of:
- one Worker named dw-memory-worker;
- one D1 database named dw-memory-db;
- one DB binding;
- per-installation HTTPS credentials and HMAC request signatures;
- AES-256-GCM encryption keys stored only as Worker secrets.

The previous FastAPI/PostgreSQL service is retained as a migration reference. Railway and PostgreSQL are no longer the target deployment. The D1 Worker and local client are implemented and routine CI/security review has passed; backup acceptance, billing verification, provisioning, and operational acceptance remain blocked.

## API contract

The Worker exposes only:
- GET /v1/health
- GET /v1/ready
- POST /v1/memory/events:batch
- GET /v1/memory/events?after=N&limit=N
- GET /v1/memory/sync-state

There are no public routes for installation enrollment/revocation, snapshots, restores, tombstone administration, arbitrary SQL, shell execution, repository writes, or DW self-modification.

## Authentication and encryption

The local client sends its revocable installation token over HTTPS. The Worker verifies its SHA-256 digest against the installation registry and verifies an HMAC-SHA-256 signature over method, exact path/query, timestamp, UUID nonce, body digest, installation ID, and key ID. Nonces are unique per installation and expire after the replay window. No plaintext token is stored or logged.

Event and snapshot payloads use AES-256-GCM with authenticated metadata. The Worker stores ciphertext, nonce, key ID, payload digest, client digest, previous digest, and server event digest. Key rotation retains old decryption keys only during a controlled overlap.

## D1 consistency model

D1 is SQLite-compatible and does not support application-issued BEGIN/COMMIT through the Worker binding. Dependent writes use ordered DB.batch operations. Event ingestion validates the complete batch, compare-and-swaps the per-installation local sequence cursor, and inserts all events in the same batch. Event inserts are guarded by the CAS result; unique constraints prevent duplicate event IDs and local sequences. Any SQL constraint failure rolls back the batch.

Append-only triggers protect events, snapshots, tombstones, integrity checkpoints, and audit records. Snapshot version/head transitions are guarded by a BEFORE INSERT trigger and updated in the same D1 batch. Download pages recheck the tombstone cutoff and verify the event hash chain and AES-GCM payload before returning data.

Internal maintenance operations support integrity checkpoints, owner-directed tombstones, snapshot creation, and snapshot restoration. They are library operations only and are not exposed as HTTP routes.

## Offline sync guarantees

The local SQLite client retains:
- maximum 100 events per upload;
- maximum 50 events per download page;
- 1 MiB request/response limits;
- bounded retries with a fresh timestamp and nonce per attempt;
- no redirect following;
- idempotent event acknowledgements;
- monotonic cursors and lost-acknowledgement safety;
- fail-closed behavior on invalid signatures, revoked installations, integrity errors, or tombstone cutoff mismatch;
- explicit owner confirmation before local tombstone reconciliation;
- no physical deletion of historical local journal rows.

## Backup and recovery

D1 Free provides 7-day point-in-time Time Travel recovery. This is same-provider recovery, not an independent off-provider backup. Restore overwrites the D1 database in place and requires a separate owner approval, a preserved restore bookmark, stopped sync traffic, verified database identity, and intact local SQLite.

Do not enable R2, Workflows, or paid backup services. Independent encrypted backups or retention beyond 7 days require an approved private Rp0 destination. If 7 days is insufficient, hosted memory must remain non-production.

## Cost and resource isolation

Workers Free has 100,000 requests/day and 10 ms CPU per request. D1 Free has a 500 MB maximum per database, 5 GB total account storage, 5 million rows read/day, 100,000 rows written/day, and 10 databases per account. Daily quota exhaustion blocks queries until reset; storage exhaustion blocks new writes/schema changes. Append-only history has no automatic physical compaction, so the 500 MB per-database cap is a material capacity risk. Workers Paid has a USD 5 monthly minimum. No paid plan, add-on, or automatic upgrade is permitted. The Rate Limiting API is approximate and location-local, not a strict global quota; DW keys it by installation identity rather than IP.

The connected Cloudflare authorization currently lacks Billing Read, so the actual account plan and billing state cannot be verified. No D1/Worker provisioning, production secret write, deployment, or traffic switch may occur until the owner can verify that the account is Free and the cost remains zero.

The Cloudflare account currently contains the ENCEP Workers encep and encep-auth-staging. They remain untouched. A read-only inspection found no rate-limit bindings on either; DW reserves a separate numeric rate-limit namespace. No DW Worker or D1 database exists yet. DW resources must be created and verified separately before those two ENCEP Workers can be considered for deletion.

## Current delivery status

- Design and execution plan: committed to the DW migration PR.
- D1 schema, Worker API, internal maintenance operations, owner-controlled enrollment, and signed Python client: implemented in PR #19.
- Latest routine CI: Worker type-check/build/schema checks passed; 33 Worker tests passed; legacy service schema tests passed; standalone validation passed. Autonomous self-modification job was skipped.
- Shared Python/TypeScript HMAC fixture and cross-owner download-isolation test passed in CI.
- Optional performance/capability benchmarks remain disabled until explicit owner instruction `uji`; 10 ms Free CPU suitability is therefore unverified.
- Billing verification: blocked by missing Billing Read permission.
- Independent backup beyond 7 days: not available at Rp0 without an approved private destination.
- Provisioning, production deployment, operational acceptance, and ENCEP cleanup: blocked and not performed.
