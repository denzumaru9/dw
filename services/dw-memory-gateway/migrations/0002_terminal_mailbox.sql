-- Owner-authenticated DW Terminal mailbox. Existing memory tables remain unchanged.
CREATE TABLE IF NOT EXISTS dw_terminal_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  direction TEXT NOT NULL CHECK(direction IN ('owner_to_dw', 'dw_to_owner')),
  client_message_id TEXT NOT NULL CHECK(length(client_message_id) BETWEEN 1 AND 96),
  body_ciphertext BLOB NOT NULL CHECK(length(body_ciphertext) > 0),
  body_nonce BLOB NOT NULL CHECK(length(body_nonce) = 12),
  encryption_key_id TEXT NOT NULL CHECK(length(encryption_key_id) BETWEEN 1 AND 32),
  body_digest TEXT NOT NULL CHECK(length(body_digest) = 64 AND body_digest NOT GLOB '*[^0-9a-f]*'),
  status TEXT NOT NULL CHECK(status IN ('pending', 'claimed', 'processed', 'delivered')),
  claimed_by TEXT,
  claimed_at INTEGER,
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
  UNIQUE(installation_id, direction, client_message_id),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id),
  CHECK((status = 'claimed' AND claimed_by IS NOT NULL AND claimed_at IS NOT NULL)
     OR (status != 'claimed' AND claimed_by IS NULL AND claimed_at IS NULL))
);
CREATE INDEX IF NOT EXISTS dw_terminal_queue_idx
  ON dw_terminal_messages(installation_id, direction, status, id);
CREATE INDEX IF NOT EXISTS dw_terminal_history_idx
  ON dw_terminal_messages(owner_id, id);
INSERT INTO dw_schema_migrations(version, schema_fingerprint)
VALUES ('0002', 'a0c60012ebf7c98887cde38b5c8760f79463d1db6cb289bef7d1853b32709d16');
