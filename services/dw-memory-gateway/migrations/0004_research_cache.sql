-- Cache bounded public research results in the existing DW D1 database.
-- Query text is represented only by a SHA-256 digest; no raw user query is persisted.
CREATE TABLE IF NOT EXISTS dw_research_cache (
  query_hash TEXT PRIMARY KEY CHECK(length(query_hash) = 64 AND query_hash NOT GLOB '*[^0-9a-f]*'),
  results_json TEXT NOT NULL CHECK(length(results_json) <= 16000),
  retrieved_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL CHECK(expires_at > retrieved_at)
);
CREATE INDEX IF NOT EXISTS dw_research_cache_expiry_idx ON dw_research_cache(expires_at);
