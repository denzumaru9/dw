-- Expand the encrypted event type allowlist without changing event payload storage.
-- Existing event rows and append-only guarantees are preserved.
DROP TRIGGER IF EXISTS dw_memory_events_immutable_update;
DROP TRIGGER IF EXISTS dw_memory_events_immutable_delete;
DROP INDEX IF EXISTS dw_memory_events_owner_cursor_idx;
DROP INDEX IF EXISTS dw_memory_events_installation_sequence_idx;

CREATE TABLE dw_memory_events_next (
  server_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
  event_id TEXT NOT NULL UNIQUE CHECK(length(event_id) = 36),
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  local_sequence INTEGER NOT NULL CHECK(local_sequence > 0),
  event_type TEXT NOT NULL CHECK(event_type IN ('engineering_task', 'validation_result', 'phase_acceptance', 'decision', 'verified_repair_pattern')),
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

INSERT INTO dw_memory_events_next (
  server_sequence, event_id, owner_id, installation_id, local_sequence, event_type,
  schema_version, payload_ciphertext, payload_nonce, encryption_key_id, payload_digest,
  client_event_digest, previous_event_digest, event_digest, received_at
)
SELECT
  server_sequence, event_id, owner_id, installation_id, local_sequence, event_type,
  schema_version, payload_ciphertext, payload_nonce, encryption_key_id, payload_digest,
  client_event_digest, previous_event_digest, event_digest, received_at
FROM dw_memory_events;

DROP TABLE dw_memory_events;
ALTER TABLE dw_memory_events_next RENAME TO dw_memory_events;

CREATE INDEX dw_memory_events_owner_cursor_idx ON dw_memory_events(owner_id, server_sequence);
CREATE INDEX dw_memory_events_installation_sequence_idx ON dw_memory_events(installation_id, local_sequence);

CREATE TRIGGER dw_memory_events_immutable_update
BEFORE UPDATE ON dw_memory_events BEGIN SELECT RAISE(ABORT, 'DW memory events are append-only'); END;
CREATE TRIGGER dw_memory_events_immutable_delete
BEFORE DELETE ON dw_memory_events BEGIN SELECT RAISE(ABORT, 'DW memory events are append-only'); END;

INSERT INTO dw_schema_migrations(version, schema_fingerprint)
VALUES ('0003', '40fabc96b010bab989ad6e92b6070bed48054f10b4d974e1cc87597778dc0e3c');
