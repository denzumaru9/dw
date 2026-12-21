-- Owner-authenticated DW Terminal mailbox. Existing memory tables remain unchanged.
CREATE TABLE IF NOT EXISTS dw_terminal_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  direction TEXT NOT NULL CHECK(direction IN ('owner_to_dw', 'dw_to_owner')),
  client_message_id TEXT NOT NULL CHECK(length(client_message_id) BETWEEN 1 AND 96),
  body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 4000),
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
VALUES ('0002', 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb');
