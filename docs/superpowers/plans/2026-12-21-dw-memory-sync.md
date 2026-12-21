# DW Local and Hosted Memory Synchronization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Extend DW's existing local SQLite memory journal with safe, resumable, bidirectional synchronization to the dedicated hosted DW memory API.

**Architecture:** Local SQLite remains durable and usable offline. A transactional outbox uploads immutable events with stable IDs and per-installation sequence numbers; a separate download cursor applies remote events locally. Hosted snapshots are derived materializations, never replacements for the event log.

**Tech Stack:** Existing DW Python package and SQLite journal, versioned JSON contracts, HTTPS client, cryptographic digests, bounded retry/backoff.

**Spec:** `docs/DW_HOSTED_MEMORY_ARCHITECTURE.md`

## Global Constraints

- Preserve existing local SQLite behavior and hash-chain verification.
- Do not move or upload `.dw/`, database files, WAL/SHM sidecars, or full raw SQLite snapshots.
- Never sync credentials, model secrets, environment variables, arbitrary files, or repository source code as memory events.
- Use stable event IDs and idempotency; never generate a new ID for a retry of the same logical event.
- No timestamp-only last-write-wins conflict handling.
- Sync failure must never disable offline local memory or delete local records.
- No DW self-modification capability, permission, or runtime path is introduced.
- Cloud sync stays opt-in until owner-controlled enrollment and secret setup are complete.

## Review Focus

- A crash after server commit but before client acknowledgement is recovered through idempotent retry.
- A crash after local download but before cursor acknowledgement cannot duplicate logical application or skip records.
- Clock skew does not reorder or overwrite concurrent events.
- Unknown schema versions are quarantined rather than dropped.
- Integrity failure blocks remote application while preserving the local database.

---

### Task 1: Map current SQLite journal to versioned memory events

**Files:**
- Inspect: `dw_engine/memory.py` and its existing tests (read-only analysis first)
- Create: `dw_engine/memory_sync_contracts.py`
- Test: `tests/test_memory_sync_contracts.py`

- [x] Identify which existing journal records are eligible for synchronization; exclude secrets, private context not approved for sync, runtime state, and arbitrary file contents.
- [x] Write failing tests for canonical serialization, event IDs, sequence constraints, schema compatibility, and payload allowlisting.
- [x] Implement a versioned event envelope without changing existing local journal semantics.
- [x] Verify focused tests pass.

### Task 2: Add transactional local outbox and remote cursor

**Files:**
- Modify: `dw_engine/memory.py` only where required to expose safe transactional hooks
- Create: `dw_engine/memory_outbox.py`
- Test: `tests/test_memory_outbox.py`

- [x] Test atomic local event + outbox insertion, stable retry identity, and cursor transaction boundaries.
- [x] Test crash/restart recovery with pending uploads.
- [x] Implement outbox and cursor storage in the existing SQLite database using bounded migrations.
- [x] Preserve WAL/FULL synchronous mode, file permissions, and hash-chain verification.
- [x] Verify tests pass.

### Task 3: Implement authenticated sync client

**Files:**
- Create: `dw_engine/memory_sync_client.py`
- Create: `dw_engine/memory_sync.py`
- Test: `tests/test_memory_sync_client.py`
- Test: `tests/test_memory_sync.py`

- [x] Test gateway TLS enforcement, auth failures, bounded retry, idempotent upload, pagination, and server cursor handling.
- [x] Test transient network failure leaves outbox intact and local reads/writes available.
- [x] Implement explicit endpoint configuration and a no-network default.
- [x] Ensure secrets are obtained from the operator's secure runtime configuration and never persisted in SQLite or logs.
- [x] Verify tests pass.

### Task 4: Add deterministic merge and quarantine behavior

**Files:**
- Create: `dw_engine/memory_merge.py`
- Test: `tests/test_memory_merge.py`

- [ ] Test causal ordering, concurrent event retention, duplicate replay, schema mismatch quarantine, and hash-chain failure.
- [ ] Implement deterministic reducers only for explicitly defined event types.
- [ ] Surface unresolved concurrent edits as conflicts; never overwrite based solely on client timestamps.
- [ ] Verify tests pass.

### Task 5: Add owner-controlled CLI and sync reporting

**Files:**
- Create: `dw_engine/memory_sync_cli.py`
- Modify: `dw_engine/cli.py` only if a stable command registration point exists
- Test: `tests/test_memory_sync_cli.py`

- [ ] Define read-only `memory-sync status` and explicitly invoked `memory-sync run` commands.
- [ ] Require owner-provided enrollment and credentials before enabling sync.
- [ ] Test dry-run, missing credential, revoked credential, and safe status output.
- [ ] Do not schedule automatic background sync until separately approved.
- [ ] Verify tests pass.

## Global completion gate

- Existing local-memory tests remain green.
- Sync tests prove crash safety, idempotency, offline continuity, conflict preservation, and integrity verification.
- No private data, secrets, or SQLite snapshots are uploaded.
- Sync is disabled by default until explicit owner enrollment.
- DW cannot use sync to write to its own source repository or alter its own security boundary.
