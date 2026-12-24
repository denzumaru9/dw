from pathlib import Path
import sqlite3
import tempfile
import unittest

from dw_engine.knowledge_retrieval import retrieve_technical_knowledge

class KnowledgeRetrievalTests(unittest.TestCase):
    def make_store(self, root):
        path = root / "dw_knowledge.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("""
                CREATE TABLE knowledge_items (
                    id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                    tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
                )
            """)
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("1", "engineering", "For C++ syntax checks use g++ -std=c++17 -fsyntax-only.", '["cpp","compiler"]',
                 "verified CI benchmark", "0" * 64, 1.0, None),
            )
        path.chmod(0o600)
        return path

    def test_retrieves_relevant_technical_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            result = retrieve_technical_knowledge("Add a C++ compiler validator", db_path=path)
            self.assertIn("g++ -std=c++17", result)

    def test_postgresql_domain_knowledge_is_available_without_database(self):
        result = retrieve_technical_knowledge("Design PostgreSQL schema migrations and query indexes", db_path=Path("/missing/knowledge.sqlite3"))
        self.assertIn("PostgreSQL engineering reference", result)
        self.assertIn("parameterized queries", result)
        self.assertIn("EXPLAIN (ANALYZE, BUFFERS)", result)

    def test_orchestration_domain_knowledge_is_available_without_database(self):
        result = retrieve_technical_knowledge("Build a distributed workflow queue with idempotent workers and retries", db_path=Path("/missing/knowledge.sqlite3"))
        self.assertIn("Workflow orchestration", result)
        self.assertIn("at-least-once delivery", result)
        self.assertIn("dead-letter queue", result)

    def test_unrelated_task_does_not_receive_domain_pack(self):
        result = retrieve_technical_knowledge("Implement a Python word count function", db_path=Path("/missing/knowledge.sqlite3"))
        self.assertEqual("", result)

    def test_missing_database_is_nonfatal(self):
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(retrieve_technical_knowledge("Python coding", db_path=Path(directory) / "missing.db"), "")

    def test_unprivate_database_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            path.chmod(0o644)
            self.assertEqual(retrieve_technical_knowledge("C++ compiler", db_path=path), "")

if __name__ == "__main__":
    unittest.main()
