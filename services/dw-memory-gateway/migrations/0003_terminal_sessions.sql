-- Persist owner-scoped Terminal conversations and attach mailbox rows to one session.
CREATE TABLE IF NOT EXISTS dw_terminal_sessions (
  session_id TEXT PRIMARY KEY CHECK(length(session_id) = 36),
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 96),
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','archived')),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  updated_at INTEGER NOT NULL DEFAULT (unixepoch()),
  FOREIGN KEY(installation_id, owner_id) REFERENCES dw_installations(installation_id, owner_id)
);
CREATE INDEX IF NOT EXISTS dw_terminal_sessions_owner_idx
  ON dw_terminal_sessions(owner_id, installation_id, status, updated_at DESC);
ALTER TABLE dw_terminal_messages ADD COLUMN session_id TEXT REFERENCES dw_terminal_sessions(session_id);
CREATE INDEX IF NOT EXISTS dw_terminal_messages_session_idx
  ON dw_terminal_messages(owner_id, installation_id, session_id, id);
