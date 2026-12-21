# DW Memory Service and PostgreSQL Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a DW-only Railway API and PostgreSQL schema for encrypted, append-only engineering-memory events, snapshots, cursors, and integrity checkpoints.

**Architecture:** A dedicated Railway service owns the memory API and is the only application allowed to connect to a separate DW PostgreSQL instance. The API verifies gateway HMAC requests, enforces installation isolation and idempotency, and performs event/cursor changes transactionally.

**Tech Stack:** Python aligned with DW's existing runtime where practical, PostgreSQL, SQL migrations, HTTPS API, HMAC-SHA-256, AES-256-GCM, Railway service variables.

**Spec:** `docs/DW_HOSTED_MEMORY_ARCHITECTURE.md`

## Global Constraints

- New Railway project: `DW-memory` (or a DW-only unique name).
- Service: `dw-memory-service`; database: `dw-memory-postgres`.
- Do not create these resources inside `ENCEP-staging`.
- PostgreSQL must remain private and reachable only from the API service.
- API ingress is HTTPS and accepts only signed gateway requests.
- Never store plaintext memory payloads or secrets in logs, repository files, fixtures, or errors.
- Do not provision paid resources, deploy, upgrade, or activate public ingress without separate explicit owner approval.
- Do not add Redis initially.
- No API operation may modify DW source code or security policy.

## Gateway trust contract

The Worker sends `X-DW-Installation-ID`, `X-DW-Gateway-Key-ID`, `X-DW-Gateway-Timestamp`, `X-DW-Gateway-Nonce`, `X-DW-Body-SHA256`, and `X-DW-Gateway-Signature`. The canonical HMAC input is the newline-separated sequence: uppercase method, exact path+query, timestamp, nonce, body digest, installation ID, key ID. Verify the signature and timestamp skew, then atomically insert `(installation_id, nonce)` into the nonce table before reading or persisting event data. Reject duplicate nonces and inactive/revoked installations. Support a bounded overlap window for key rotation.

## Review Focus

- Duplicate event IDs with identical content are idempotent; changed content under the same ID is rejected.
- A transaction failure never advances sync cursors without persisting the corresponding events.
- Cross-installation access is rejected even if an event ID is guessed.
- Encryption key rotation preserves access to historical ciphertext without exposing keys.
- Concurrent uploads cannot allocate duplicate server sequence values or lose events.

---

### Task 1: Define schema migrations and database contracts

**Files:**
- Create: `services/dw-memory-service/migrations/001_initial.sql`
- Create: `services/dw-memory-service/dw_memory_service/db.py`
- Create: `services/dw-memory-service/dw_memory_service/migrate.py`
- Create: `services/dw-memory-service/tests/test_schema.py`
- Create: `services/dw-memory-service/requirements.txt`
- Create: `services/dw-memory-service/Dockerfile`
- Create: `services/dw-memory-service/README.md`

- [x] Write failing tests for required tables, uniqueness, foreign keys, and append-only event constraints.
- [x] Run tests and verify expected failures.
- [x] Implement migration for installation registry, events, snapshots, sync cursors, integrity checkpoints, gateway nonce replay records, and metadata-only security audit.
- [x] Add least-privilege role/setup instructions; no superuser at runtime.
- [x] Verify schema tests pass against an isolated PostgreSQL 16 CI service database.

### Task 2: Implement gateway authentication and encryption

**Files:**
- Create: `services/dw-memory-service/src/auth.py`
- Create: `services/dw-memory-service/src/crypto.py`
- Test: `services/dw-memory-service/tests/test_auth.py`
- Test: `services/dw-memory-service/tests/test_crypto.py`

- [x] Test HMAC verification over method/path/timestamp/nonce/body digest/installation ID/key ID, timestamp tolerance, nonce replay, overlapping key-ID rotation, and installation revocation.
- [x] Test AES-GCM round-trip, tampered ciphertext, invalid nonce, and unknown key ID.
- [x] Implement constant-time signature verification, PostgreSQL-atomic nonce reservation, active-installation checks before event persistence, and authenticated encryption.
- [x] Keep installation credentials, gateway HMAC keys, and data-encryption keys logically separate.
- [x] Verify focused gateway-auth and encryption checks in the PR CI workflow.

### Task 3: Implement idempotent event ingestion and download

**Files:**
- Create: `services/dw-memory-service/dw_memory_service/events.py`
- Create: `services/dw-memory-service/tests/test_events.py`
- Create: `services/dw-memory-service/dw_memory_service/app.py`

- [x] Add bounded event-batch validation and installation binding.
- [x] Add idempotent event-ID handling; reject changed content under an existing ID.
- [x] Serialize per-installation sequence allocation and update upload cursors in the same transaction as event persistence.
- [x] Encrypt payloads before persistence and decrypt only for the authenticated owner during download.
- [x] Add owner-scoped pagination, sync-state reads, and server-side event-chain verification.
- [x] Verify service integration and event API tests in the PostgreSQL 16 CI workflow (27 tests passed).

### Task 3: Implement idempotent event ingestion and download

**Files:**
- Create: `services/dw-memory-service/src/events.py`
- Create: `services/dw-memory-service/src/routes.py`
- Test: `services/dw-memory-service/tests/test_events.py`

- [ ] Test event ID idempotency, same-ID/different-digest conflict, sequence uniqueness, bounded batch size, and cross-installation denial.
- [ ] Test rollback on mid-batch database error and cursor atomicity.
- [ ] Implement transactionally bounded append and paginated fetch.
- [ ] Verify tests pass.

### Task 4: Implement snapshots, integrity, and retention contracts

**Files:**
- Create: `services/dw-memory-service/src/snapshots.py`
- Create: `services/dw-memory-service/src/integrity.py`
- Test: `services/dw-memory-service/tests/test_snapshots.py`
- Test: `services/dw-memory-service/tests/test_integrity.py`

- [x] Implement compare-and-swap encrypted snapshot promotion and event-chain verification.
- [x] Add snapshot round-trip, stale-version rejection, and tombstone invalidation coverage.
- [x] Implement append-only integrity checkpoints, chain verification, and owner-scoped tombstone records.
- [x] Make sync downloads and retries honor owner tombstone cutoffs without physically deleting immutable history.
- [x] Document the required encrypted-backup, retention, and isolated restore procedure; no provider backup is enabled before owner approval.
- [ ] Verify snapshot/integrity/tombstone tests in CI.

### Task 5: Add health, limits, and operational packaging

**Files:**
- Create: `services/dw-memory-service/src/app.py`
- Create: `services/dw-memory-service/Dockerfile`
- Create: `services/dw-memory-service/railway.toml` (only if required by chosen deployment configuration)
- Create: `services/dw-memory-service/README.md`

- [x] Add separate liveness and readiness endpoints without exposing DB URLs, credentials, or memory.
- [x] Align request, query, download-page, and response-size bounds with the edge Worker; retain rate limiting, DB statement/lock timeouts, and safe errors.
- [x] Document Railway internal DB connectivity and environment variable names without values.
- [x] Verify readiness, response-size, and edge page-limit guards in CI (PostgreSQL 16 and Workers runtime); container build remains a separate packaging check.
- [ ] Stop before provisioning PostgreSQL, creating Railway service, setting production secrets, or deploying; separate owner approval is required.

## Global completion gate

- Database schema, API, idempotency, encryption, and integrity tests pass.
- Independent review finds no public database ingress or secret leakage.
- Database is isolated from every ENCEP resource.
- No production infrastructure is provisioned or deployed without separate explicit owner approval.
- DW self-modification and repository-write capabilities are absent.


## Post-merge local client follow-up: owner-confirmed tombstone reconciliation
- [x] Add an explicit owner-confirmation command that re-reads authenticated server state and requires the exact cutoff.
- [x] Record logical invalidation of affected local sync records without physically erasing append-only history.
- [x] Advance local download cursor transactionally to the confirmed cutoff.
- [x] Resume sync only when the local acknowledged cutoff exactly matches the current hosted cutoff; fail closed on regression or a newer cutoff.
- [x] Add regression coverage and document operator behavior.
- [ ] Verify the follow-up in standard CI before considering it complete.
