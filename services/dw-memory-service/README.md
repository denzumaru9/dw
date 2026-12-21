# DW Memory Service

Dedicated PostgreSQL-backed API for DW hosted memory. This package is isolated from ENCEP and has no repository, shell, deployment, or self-modification permissions.

## Local schema checks

Requires Python 3.12+ and an isolated PostgreSQL 16 database.

```bash
python -m pip install -r requirements.txt
export DATABASE_URL="postgresql://dw_test:dw_test_password@localhost:5432/dw_memory_test"
python -m unittest discover -s tests -v
```

The migration runner applies versioned SQL once and records SHA-256 checksums. Editing an already-applied migration is rejected; add a new numbered migration instead. Run it explicitly with `python -m dw_memory_service.migrate` using a migration-owner database role. The API will not auto-migrate on startup. Production migrations must run with a separate migration-owner role. The application runtime role must not own append-only tables and must not receive UPDATE, DELETE, TRUNCATE, or DDL privileges on events, snapshots, checkpoints, or security audit records.

## Runtime configuration (later task)

- `DATABASE_URL`: private Railway PostgreSQL connection string.
- `DW_GATEWAY_HMAC_KEYS`: JSON object mapping gateway key IDs to raw HMAC secrets. Keep current and previous key IDs during a controlled rotation window.
- `DW_MEMORY_ENCRYPTION_KEYS`: JSON object mapping encryption key IDs to base64-encoded 32-byte AES-256-GCM keys.
- `DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID`: key ID used for new event/snapshot encryption.

No production credentials, database, Railway project, or deployment are created by this repository change. Migrations are explicit and are not automatically run by application startup.

## Snapshot and integrity operations

The service includes internal encrypted snapshot promotion/restore, event-chain verification, append-only integrity checkpoints, and owner-authorized tombstone primitives. These are not public HTTP routes. Snapshot promotion uses an expected-version compare-and-swap; restore fails closed if the event chain or authenticated ciphertext cannot be verified. Tombstones are logical deletion markers only: immutable event history is retained, but sync responses disclose the cutoff and downloads do not re-deliver tombstoned records. No administrative/tombstone route is enabled.
