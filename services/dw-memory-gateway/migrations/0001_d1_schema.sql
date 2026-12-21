CREATE TABLE IF NOT EXISTS dw_schema_migrations (
  version TEXT PRIMARY KEY,
  schema_fingerprint TEXT NOT NULL CHECK(length(schema_fingerprint) = 64),
  applied_at INTEGER NOT NULL DEFAULT (unixepoch())
);

CREATE TABLE IF NOT EXISTS dw_installations (
  installation_id TEXT PRIMARY KEY CHECK(length(installation_id) BETWEEN 1 AND 96 AND installation_id NOT GLOB '*[^A-Za-z0-9_-]*'),
  owner_id TEXT NOT NULL CHECK(length(owner_id) BETWEEN 1 AND 96 AND owner_id NOT GLOB '*[^A-Za-z0-9_-]*'),
  token_sha256 TEXT NOT NULL UNIQUE CHECK(length(token_sha256) = 64 AND token_sha256 NOT GLOB '*[^0-9a-f]*'),
  status TEXT NOT NULL CHECK(status IN ('active', 'revoked')),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  revoked_at INTEGER,
  last_seen_at INTEGER,
  UNIQUE(installation_id, owner_id),
  CHECK((status = 'active' AND revoked_at IS NULL) OR (status = 'revoked' AND revoked_at IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS dw_gateway_nonces (
  installation_id TEXT NOT NULL REFERENCES dw_installations(installation_id),
  nonce TEXT NOT NULL CHECK(length(nonce) = 36),
  gateway_key_id TEXT NOT NULL CHECK(length(gateway_key_id) BETWEEN 1 AND 32 AND gateway_key_id NOT GLOB '*[^A-Za-z0-9._-]*'),
  issued_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL,
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  PRIMARY KEY(installation_id, nonce),
  CHECK(expires_at > issued_at)
);
CREATE INDEX IF NOT EXISTS dw_gateway_nonces_expiry_idx ON dw_gateway_nonces(expires_at);

CREATE TABLE IF NOT EXISTS dw_memory_events (
  server_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE CHECK(length(event_id) = 36),
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  local_sequence INTEGER NOT NULL CHECK(local_sequence > 0),
  event_type TEXT NOT NULL CHECK(event_type IN ('engineering_task', 'validation_result', 'phase_acceptance', 'decision')),
  schema_version INTEGER NOT NULL CHECK(schema_version > 0),
  payload_ciphertext BLOB NOT NULL CHECK(length(payload_ciphertext) > 0),
  payload_nonce BLOB NOT NULL CHECK(length(payload_nonce) = 12),
  encryption_key_id TEXT NOT NULL CHECK(length(encryption_key_id) BETWEEN 1 AND 32 AND encryption_key_id NOT GLOB '*[^A-Za-z0-9._-]*'),
  payload_digest TEXT NOT NULL CHECK(length(payload_digest) = 64 AND payload_digest NOT GLOB '*[^0-9a-f]*'),
  client_event_digest TEXT NOT NULL CHECK(length(client_event_digest) = 64 AND client_event_digest NOT GLOB '*[^0-9a-f]*'),
  previous_event_digest TEXT NOT NULL CHECK(length(previous_event_digest) = 64 AND previous_event_digest NOT GLOB '*[^0-9a-f]*'),
  event_digest TEXT NOT NULL CHECK(length(event_digest) = 64 AND event_digest NOT GLOB '*[^0-9a-f]*'),
  received_at INTEGER NOT NULL DEFAULT (unixepoch()),
  UNIQUE(installation_id, local_sequence),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id)
);
CREATE INDEX IF NOT EXISTS dw_memory_events_owner_cursor_idx ON dw_memory_events(owner_id, server_sequence);
CREATE INDEX IF NOT EXISTS dw_memory_events_installation_sequence_idx ON dw_memory_events(installation_id, local_sequence);

CREATE TABLE IF NOT EXISTS dw_memory_snapshots (
  snapshot_id TEXT PRIMARY KEY CHECK(length(snapshot_id) = 36),
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  schema_version INTEGER NOT NULL CHECK(schema_version > 0),
  covered_server_sequence INTEGER NOT NULL CHECK(covered_server_sequence >= 0),
  payload_ciphertext BLOB NOT NULL CHECK(length(payload_ciphertext) > 0),
  payload_nonce BLOB NOT NULL CHECK(length(payload_nonce) = 12),
  encryption_key_id TEXT NOT NULL CHECK(length(encryption_key_id) BETWEEN 1 AND 32 AND encryption_key_id NOT GLOB '*[^A-Za-z0-9._-]*'),
  payload_digest TEXT NOT NULL CHECK(length(payload_digest) = 64 AND payload_digest NOT GLOB '*[^0-9a-f]*'),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  snapshot_version INTEGER NOT NULL DEFAULT 1 CHECK(snapshot_version > 0),
  previous_snapshot_id TEXT,
  tombstone_through_server_sequence INTEGER NOT NULL DEFAULT 0 CHECK(tombstone_through_server_sequence >= 0),
  UNIQUE(installation_id, covered_server_sequence, payload_digest),
  UNIQUE(snapshot_id, installation_id, owner_id),
  UNIQUE(installation_id, snapshot_version),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id),
  FOREIGN KEY(previous_snapshot_id, installation_id, owner_id)
    REFERENCES dw_memory_snapshots(snapshot_id, installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_snapshot_heads (
  installation_id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL,
  snapshot_id TEXT NOT NULL,
  snapshot_version INTEGER NOT NULL CHECK(snapshot_version > 0),
  covered_server_sequence INTEGER NOT NULL CHECK(covered_server_sequence >= 0),
  updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id),
  FOREIGN KEY(snapshot_id, installation_id, owner_id)
    REFERENCES dw_memory_snapshots(snapshot_id, installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_memory_tombstones (
  tombstone_id TEXT PRIMARY KEY CHECK(length(tombstone_id) = 36),
  owner_id TEXT NOT NULL,
  actor_installation_id TEXT NOT NULL,
  through_server_sequence INTEGER NOT NULL CHECK(through_server_sequence > 0),
  reason_code TEXT NOT NULL CHECK(reason_code IN ('owner_request', 'retention_policy', 'security_incident')),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  FOREIGN KEY(actor_installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id),
  UNIQUE(owner_id, through_server_sequence)
);
CREATE INDEX IF NOT EXISTS dw_memory_tombstones_owner_cutoff_idx
  ON dw_memory_tombstones(owner_id, through_server_sequence DESC);

CREATE TRIGGER IF NOT EXISTS dw_memory_snapshots_version_guard
BEFORE INSERT ON dw_memory_snapshots
BEGIN
  SELECT CASE
    WHEN NEW.snapshot_version != COALESCE(
      (SELECT snapshot_version FROM dw_snapshot_heads
       WHERE installation_id = NEW.installation_id AND owner_id = NEW.owner_id), 0
    ) + 1
    THEN RAISE(ABORT, 'snapshot_version_conflict')
  END;
  SELECT CASE
    WHEN NEW.previous_snapshot_id IS NOT (
      SELECT snapshot_id FROM dw_snapshot_heads
      WHERE installation_id = NEW.installation_id AND owner_id = NEW.owner_id
    )
    THEN RAISE(ABORT, 'snapshot_head_conflict')
  END;
END;

CREATE TABLE IF NOT EXISTS dw_sync_cursors (
  installation_id TEXT PRIMARY KEY,
  owner_id TEXT NOT NULL,
  last_accepted_local_sequence INTEGER NOT NULL DEFAULT 0 CHECK(last_accepted_local_sequence >= 0),
  last_delivered_server_sequence INTEGER NOT NULL DEFAULT 0 CHECK(last_delivered_server_sequence >= 0),
  updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_integrity_checkpoints (
  checkpoint_id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  first_server_sequence INTEGER NOT NULL CHECK(first_server_sequence > 0),
  last_server_sequence INTEGER NOT NULL CHECK(last_server_sequence >= first_server_sequence),
  chain_digest TEXT NOT NULL CHECK(length(chain_digest) = 64 AND chain_digest NOT GLOB '*[^0-9a-f]*'),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  UNIQUE(installation_id, last_server_sequence),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id)
);

CREATE TABLE IF NOT EXISTS dw_security_audit (
  audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
  installation_id TEXT,
  action TEXT NOT NULL CHECK(length(action) BETWEEN 1 AND 64),
  outcome TEXT NOT NULL CHECK(length(outcome) BETWEEN 1 AND 32),
  http_status INTEGER,
  request_id TEXT,
  gateway_key_id TEXT,
  created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS dw_security_audit_created_idx ON dw_security_audit(created_at);

CREATE TRIGGER IF NOT EXISTS dw_memory_events_immutable_update
BEFORE UPDATE ON dw_memory_events BEGIN SELECT RAISE(ABORT, 'DW memory events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_memory_events_immutable_delete
BEFORE DELETE ON dw_memory_events BEGIN SELECT RAISE(ABORT, 'DW memory events are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_memory_snapshots_immutable_update
BEFORE UPDATE ON dw_memory_snapshots BEGIN SELECT RAISE(ABORT, 'DW snapshots are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_memory_snapshots_immutable_delete
BEFORE DELETE ON dw_memory_snapshots BEGIN SELECT RAISE(ABORT, 'DW snapshots are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_integrity_checkpoints_immutable_update
BEFORE UPDATE ON dw_integrity_checkpoints BEGIN SELECT RAISE(ABORT, 'DW checkpoints are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_integrity_checkpoints_immutable_delete
BEFORE DELETE ON dw_integrity_checkpoints BEGIN SELECT RAISE(ABORT, 'DW checkpoints are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_memory_tombstones_immutable_update
BEFORE UPDATE ON dw_memory_tombstones BEGIN SELECT RAISE(ABORT, 'DW tombstones are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_memory_tombstones_immutable_delete
BEFORE DELETE ON dw_memory_tombstones BEGIN SELECT RAISE(ABORT, 'DW tombstones are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_security_audit_immutable_update
BEFORE UPDATE ON dw_security_audit BEGIN SELECT RAISE(ABORT, 'DW audit records are append-only'); END;
CREATE TRIGGER IF NOT EXISTS dw_security_audit_immutable_delete
BEFORE DELETE ON dw_security_audit BEGIN SELECT RAISE(ABORT, 'DW audit records are append-only'); END;

INSERT INTO dw_schema_migrations (version, schema_fingerprint) VALUES ('0001', 'c4ce1b9ca9f6aa8457437bcb5d5e440389499fb570474fc8b68264167d9377c4');
