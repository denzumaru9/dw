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
-- Preserve pre-session mailbox history in one clearly labelled legacy conversation per Owner installation.
INSERT INTO dw_terminal_sessions (session_id,owner_id,installation_id,title,status,created_at,updated_at)
SELECT
  lower(hex(randomblob(4))) || '-' || lower(hex(randomblob(2))) || '-4' ||
  substr(lower(hex(randomblob(2))),2) || '-8' ||
  substr(lower(hex(randomblob(2))),2) || '-' || lower(hex(randomblob(6))),
  owner_id, installation_id, 'Riwayat sebelumnya', 'active', MIN(created_at), MAX(updated_at)
FROM dw_terminal_messages
GROUP BY owner_id, installation_id;
UPDATE dw_terminal_messages
SET session_id = (
  SELECT s.session_id FROM dw_terminal_sessions s
  WHERE s.owner_id = dw_terminal_messages.owner_id
    AND s.installation_id = dw_terminal_messages.installation_id
    AND s.title = 'Riwayat sebelumnya'
  ORDER BY s.created_at ASC LIMIT 1
)
WHERE session_id IS NULL;
CREATE INDEX IF NOT EXISTS dw_terminal_messages_session_idx
  ON dw_terminal_messages(owner_id, installation_id, session_id, id);
