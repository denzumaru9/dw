# Legacy DW Memory Service (PostgreSQL migration source)

This FastAPI/PostgreSQL service is retained as a migration reference only. The target hosted-memory runtime is the dedicated Cloudflare Worker + D1 implementation documented in docs/DW_CLOUDFLARE_D1_DESIGN.md. Do not provision or deploy this legacy service. This package is isolated from ENCEP and has no repository, shell, deployment, or self-modification permissions.

## Local schema checks

Requires Python 3.12+ and an isolated PostgreSQL 16 database.

```bash
python -m pip install -r requirements.txt
export DATABASE_URL="postgresql://dw_test:dw_test_password@localhost:5432/dw_memory_test"
python -m unittest discover -s tests -v
```

The migration runner applies versioned SQL once and records SHA-256 checksums. Editing an already-applied migration is rejected; add a new numbered migration instead. Run it explicitly with `python -m dw_memory_service.migrate` using a migration-owner database role. The API will not auto-migrate on startup. Production migrations must run with a separate migration-owner role. The application runtime role must not own append-only tables and must not receive UPDATE, DELETE, TRUNCATE, or DDL privileges on events, snapshots, checkpoints, or security audit records.

## Runtime configuration (later task)

- `DATABASE_URL`: legacy private PostgreSQL connection string, retained only for local migration verification.
- `DW_GATEWAY_HMAC_KEYS`: legacy gateway keyring used only by the reference service.
- `DW_MEMORY_ENCRYPTION_KEYS`: base64-encoded 32-byte AES-256-GCM keys.
- `DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID`: active encryption key ID.

No production credentials, database, Railway project, or deployment are created. The PostgreSQL service is not the target runtime. Its migrations remain a source of truth for the D1 port.

## Snapshot and integrity operations

The service includes internal encrypted snapshot promotion/restore, event-chain verification, append-only integrity checkpoints, and owner-authorized tombstone primitives. These are not public HTTP routes. Snapshot promotion uses an expected-version compare-and-swap; restore fails closed if the event chain or authenticated ciphertext cannot be verified. Tombstones are logical deletion markers only: immutable event history is retained, but sync responses disclose the cutoff and downloads do not re-deliver tombstoned records. No administrative/tombstone route is enabled.


## Health, readiness, limits, and backups

- `GET /v1/health` is a minimal liveness response. `GET /v1/ready` checks configured gateway/encryption keyrings and required PostgreSQL tables without returning configuration values. Neither endpoint exposes memory or secrets.
- The API and Worker cap request bodies at 1 MiB, bound query strings, cap event downloads at 50 records, and cap serialized API responses at 1 MiB. PostgreSQL connections use bounded connect, statement, and lock timeouts.
- The target D1 Free tier provides 7-day point-in-time Time Travel recovery, but it is not an independent off-provider backup and restore overwrites the database in place. The owner must explicitly accept this retention window. Longer retention or independent encrypted backups remain blocked until a safe private Rp0 destination is approved. Never use ENCEP resources or public repository artifacts for backups.

## Pull-request acceptance boundary (no deployment)

The Memory Service is a legacy/reference implementation; the dedicated Cloudflare Worker + D1 described above is the target hosted runtime. The PR workflow uses an ephemeral PostgreSQL 16 service to validate migration, schema, encryption, integrity, and API contracts, then builds a local container and verifies its non-root user. It does not deploy the container, connect to a production database, provision infrastructure, or migrate live data. A passing run validates the reference contracts and migration source used for the D1 port; it is not proof of live Cloudflare D1 integration.
