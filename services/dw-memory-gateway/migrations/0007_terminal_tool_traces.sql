-- Separate allowlisted tool telemetry from the legacy lifecycle CHECK constraint.
-- No message text, query text, URLs, source content, or credentials are stored.
CREATE TABLE IF NOT EXISTS dw_terminal_tool_traces (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  message_id INTEGER,
  run_id TEXT NOT NULL CHECK(length(run_id) BETWEEN 1 AND 64),
  event TEXT NOT NULL CHECK(event IN ('tool_started','tool_completed','tool_failed')),
  capability TEXT NOT NULL CHECK(capability IN ('internet_research','github_public_read')),
  operation TEXT NOT NULL CHECK(operation IN ('search_public_information','read_public_repository','read_public_file')),
  source TEXT NOT NULL CHECK(source IN ('web_search','github_public')),
  outcome TEXT CHECK(outcome IS NULL OR outcome IN ('success','NetworkingUnavailable','RuntimeError','ValueError','OSError')),
  duration_ms INTEGER CHECK(duration_ms IS NULL OR duration_ms BETWEEN 0 AND 180000),
  created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS dw_terminal_tool_traces_owner_cursor_idx
  ON dw_terminal_tool_traces(owner_id, id);
CREATE INDEX IF NOT EXISTS dw_terminal_tool_traces_message_idx
  ON dw_terminal_tool_traces(owner_id, message_id, id);
