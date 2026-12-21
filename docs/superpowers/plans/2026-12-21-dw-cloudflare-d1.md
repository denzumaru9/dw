# DW Cloudflare Workers + D1 Migration Plan

> Status: approved to execute by owner on 2026-12-21. This plan does not authorize provisioning while the zero-cost gate is unverified.

## Goal
Replace the Railway/PostgreSQL hosted-memory service with a dedicated Cloudflare Worker that directly serves the existing versioned memory API using a dedicated D1 database, while preserving local SQLite offline-first behavior and all security/integrity guarantees.

## Audited source contracts
- FastAPI routes and bounds: services/dw-memory-service/dw_memory_service/app.py.
- HMAC and replay protection: services/dw-memory-service/dw_memory_service/gateway_auth.py.
- AES-256-GCM: services/dw-memory-service/dw_memory_service/encryption.py.
- Event validation: services/dw-memory-service/dw_memory_service/contracts.py.
- Event ingest/download/hash-chain: services/dw-memory-service/dw_memory_service/events.py.
- PostgreSQL schema baseline: services/dw-memory-service/migrations/001_initial.sql plus additive snapshot/tombstone migrations.
- Local HTTP contract: dw_engine/memory_sync_client.py and dw_engine/memory_sync.py.

## Work packages

### WP1 — Complete schema/API inventory
- [x] Read the current FastAPI route allowlist and request/response limits.
- [x] Read gateway authentication, event contract, encryption, and event-ingestion logic.
- [x] Read the initial PostgreSQL schema and local SQLite client contract.
- [x] Inventory every additive PostgreSQL migration and snapshot/tombstone field before final D1 schema freeze.
- [ ] Record exact request/response examples and error mappings in contract fixtures.

### WP2 — D1 schema and atomic design
- [x] Convert all tables, indexes, constraints, and append-only triggers to SQLite/D1-compatible SQL.
- [x] Replace PostgreSQL sequence/row locks with AUTOINCREMENT plus per-installation cursor compare-and-swap.
- [x] Use D1 batch for atomic cursor + event writes; verify CAS results explicitly because zero-row updates do not fail a batch.
- [x] Make nonce reservation unique and idempotent; reject replays fail-closed.
- [x] Add a D1 schema-version fingerprint and readiness checks for all required tables and immutability triggers.
- [x] Validate foreign keys, trigger immutability, and D1-supported SQL syntax in Miniflare/Wrangler local runtime.

### WP3 — Worker API migration
- [x] Implement strict route/method/query/content-type allowlists and 1 MiB request/response limits.
- [x] Implement installation-token hash validation and per-installation HMAC request signing with timestamp/nonce replay protection.
- [x] Port AES-256-GCM using Web Crypto, including canonical authenticated metadata and key IDs.
- [x] Port event validation, idempotent ingestion, sequence CAS, hash-chain verification, owner-scoped download, and sync state.
- [x] Port health/readiness with no configuration, secret, or memory disclosure.
- [x] Keep enrollment, revocation, tombstone admin, snapshot, and restore routes disabled; internal snapshot, tombstone, and integrity maintenance functions are implemented without HTTP routes.

### WP4 — Local SQLite client integration
- [x] Add request timestamp, UUID nonce, body digest, and HMAC signature headers.
- [x] Preserve installation-token handling and never persist credentials in SQLite or logs.
- [x] Preserve 100-event upload, 50-event download, 1 MiB request/response, bounded retries, no redirects, and exact response validation.
- [x] Preserve lost-ack retry cursor semantics and owner-confirmed tombstone reconciliation.
- [x] Add a shared HMAC signing fixture consumed by both the Worker and Python client tests.

### WP5 — Routine CI
- [x] Add strict TypeScript type-check, Worker build, and D1 schema checks to CI.
- [x] Add Worker route/auth/crypto/event tests in local Workers runtime.
- [x] Add D1 migration, atomic batch/CAS, idempotency, replay, tombstone, snapshot, and hash-chain tests.
- [x] Run existing DW standard validation CI; the autonomous self-modification job remains skipped.
- [x] Keep optional capability, algorithm, and benchmark assessments disabled until the owner says uji.

### WP6 — Backup/security/cost review
- [x] Verify official D1 Time Travel: always enabled, 7-day point-in-time recovery on Workers Free, no additional restore/history charge; restore overwrites the database in place.
- [ ] Verify the provisioned D1 database uses the production storage backend and rehearse a restore only after separate owner approval.
- [ ] Obtain owner acceptance of the 7-day recovery window. Independent long-term encrypted backup remains unavailable at Rp0 without an approved private destination; block production readiness if longer retention is required.
- [x] Review key rotation, revocation, layered rate limiting, request bounds, error redaction, and append-only behavior.
- [x] Verify there are no ENCEP dependencies or shared resources in the DW Worker configuration and code; Cloudflare ENCEP resources remain unchanged.
- [ ] Record the account Free-plan and billing evidence before provisioning; Billing Read is unavailable to the connected authorization.

### WP7 — Provisioning and isolation
- [ ] Provision only dw-memory-worker and dw-memory-db after billing:read or equivalent verified evidence confirms zero cost.
- [ ] Do not activate paid subscriptions, R2, Durable Objects, KV, or any paid add-on.
- [ ] Add only DW-specific secrets after owner-approved secure configuration; never write values to Git.
- [ ] Verify Worker bindings, routes, secrets, D1 ID, logs, and resource names are DW-only.
- [ ] Keep both ENCEP Workers unchanged until all DW operational gates pass.

### WP8 — Operational acceptance and ENCEP cleanup
- [ ] Verify local offline operation with hosted memory unavailable.
- [ ] Verify signed upload/download, replay rejection, cross-installation isolation, cursor safety, tombstone confirmation, and integrity checks through routine CI.
- [ ] Verify backup/export and isolated restore without deleting local data.
- [ ] Confirm no charges and no ENCEP dependency.
- [ ] Only after all gates pass, evaluate deletion of encep and encep-auth-staging. Do not delete any other resource or the Cloudflare account.

## Current hard blocker
The connected Cloudflare API authorization can list Workers and D1 databases but billing profile and subscription reads return HTTP 403 because Billing Read scope is not granted. The current account plan and billing state are therefore unverified. Resource creation, secret writes, and deployment remain blocked. Code and CI work can continue independently.

## Delivery policy
Consolidate changes into one active PR where technically practical. Do not merge or deploy without successful required CI and review. Keep repository public during development. Do not modify DW through DW's own worker; all maintenance remains an external owner-authorized engineering action.
