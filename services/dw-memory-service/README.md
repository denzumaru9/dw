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


## Health, readiness, limits, and backups

- `GET /v1/health` is a minimal liveness response. `GET /v1/ready` checks configured gateway/encryption keyrings and required PostgreSQL tables without returning configuration values. Neither endpoint exposes memory or secrets.
- The API and Worker cap request bodies at 1 MiB, bound query strings, cap event downloads at 50 records, and cap serialized API responses at 1 MiB. PostgreSQL connections use bounded connect, statement, and lock timeouts.
- Production backup policy is not active yet. Before provisioning, the owner must approve a DW-only provider-managed encrypted backup plan, retention period, restore-point objective, and cost. A restore must target an isolated DW-only database, apply checksum-verified migrations, verify event chains/checkpoints, validate snapshot ciphertext and tombstone cutoffs, and preserve local SQLite data. Never use ENCEP resources or public repository artifacts for backups.


## Health, readiness, limits, and backups

- `GET /v1/health` is a minimal liveness response. `GET /v1/ready` checks configured gateway/encryption keyrings and required PostgreSQL tables without returning configuration values. Neither endpoint exposes memory or secrets.
- The API and Worker cap request bodies at 1 MiB, bound query strings, cap event downloads at 50 records, and cap serialized API responses at 1 MiB. PostgreSQL connections use bounded connect, statement, and lock timeouts.
- Production backup policy is not active yet. Before provisioning, the owner must approve a DW-only provider-managed encrypted backup plan, retention period, restore-point objective, and cost. A restore must target an isolated DW-only database, apply checksum-verified migrations, verify event chains/checkpoints, validate snapshot ciphertext and tombstone cutoffs, and preserve local SQLite data. Never use ENCEP resources or public repository artifacts for backups.
