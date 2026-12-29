-- Persist only allowlisted execution metadata; never prompts, messages, source, or credentials.
CREATE TABLE IF NOT EXISTS dw_terminal_execution_traces (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  owner_id TEXT NOT NULL,
  installation_id TEXT NOT NULL,
  message_id INTEGER,
  reply_id INTEGER,
  run_id TEXT NOT NULL CHECK(length(run_id) BETWEEN 1 AND 64),
  event TEXT NOT NULL CHECK(event IN (
    'runner_claimed','message_received','context_loaded','inference_started',
    'inference_chunk','inference_completed','reply_persisted','execution_failed','execution_completed'
  )),
  provider TEXT CHECK(provider IS NULL OR provider IN ('local','inferway','unknown')),
  model TEXT CHECK(model IS NULL OR length(model) <= 120),
  duration_ms INTEGER CHECK(duration_ms IS NULL OR duration_ms BETWEEN 0 AND 180000),
  chunk_count INTEGER CHECK(chunk_count IS NULL OR chunk_count BETWEEN 0 AND 1000),
  char_count INTEGER CHECK(char_count IS NULL OR char_count BETWEEN 0 AND 4000),
  processed_count INTEGER CHECK(processed_count IS NULL OR processed_count BETWEEN 0 AND 10),
  status TEXT CHECK(status IS NULL OR length(status) <= 48),
  error_type TEXT CHECK(error_type IS NULL OR length(error_type) <= 64),
  runtime_kind TEXT CHECK(runtime_kind IS NULL OR runtime_kind IN ('github_actions_ephemeral','local')),
  created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS dw_terminal_traces_owner_cursor_idx
  ON dw_terminal_execution_traces(owner_id, id);
CREATE INDEX IF NOT EXISTS dw_terminal_traces_message_idx
  ON dw_terminal_execution_traces(owner_id, message_id, id);
