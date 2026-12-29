-- Store only explicit response feedback metadata; no prompt or reply text.
CREATE TABLE IF NOT EXISTS dw_terminal_feedback (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  message_id INTEGER NOT NULL CHECK(message_id > 0),
  rating TEXT NOT NULL CHECK(rating IN ('helpful','too_long','unclear','incorrect','irrelevant')),
  response_sha256 TEXT NOT NULL CHECK(length(response_sha256) = 64 AND response_sha256 NOT GLOB '*[^0-9a-f]*'),
  response_chars INTEGER NOT NULL CHECK(response_chars BETWEEN 1 AND 4000),
  created_at INTEGER NOT NULL DEFAULT (unixepoch()),
  UNIQUE(owner_id, message_id)
);
CREATE INDEX IF NOT EXISTS dw_terminal_feedback_owner_time_idx
  ON dw_terminal_feedback(owner_id, created_at);
