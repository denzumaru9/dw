from pathlib import Path
import hashlib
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
            compiler_note = "For C++ syntax checks use g++ -std=c++17 -fsyntax-only."
            algorithm_note = "Dijkstra shortest path uses a min-priority queue."
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("1", "engineering", compiler_note, '["cpp","compiler"]',
                 "verified CI benchmark", hashlib.sha256(compiler_note.encode("utf-8")).hexdigest(), 1.0, None),
            )
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("2", "algorithms", algorithm_note,
                 '["graph","algorithm","shortest path"]', "verified algorithm assessment",
                 hashlib.sha256(algorithm_note.encode("utf-8")).hexdigest(), 2.0, None),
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

    def test_tampered_private_content_is_not_retrieved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            with sqlite3.connect(path) as db:
                db.execute(
                    "UPDATE knowledge_items SET content=? WHERE id='1'",
                    ("DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY",),
                )
            result = retrieve_technical_knowledge(
                "DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY", db_path=path
            )
            self.assertNotIn("DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY", result)
            self.assertNotIn("g++ -std=c++17", result)

    def test_nonprivate_parent_directory_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            path.parent.chmod(0o755)
            result = retrieve_technical_knowledge("C++ compiler", db_path=path)
            self.assertNotIn("g++ -std=c++17", result)

    def test_unprivate_database_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            path.chmod(0o644)
            self.assertEqual(retrieve_technical_knowledge("C++ compiler", db_path=path), "")


    def test_algorithm_design_reference_is_available_without_database(self):
        result = retrieve_technical_knowledge(
            "Implement dynamic programming for weighted interval scheduling and analyze time complexity",
            db_path=Path("/missing/knowledge.sqlite3"),
        )
        self.assertIn("Algorithm design reference", result)
        self.assertIn("state, transition, base cases", result)
        self.assertIn("worst-case", result)

    def test_data_structure_reference_is_available_without_database(self):
        result = retrieve_technical_knowledge(
            "Choose a trie, hash map, and priority queue data structure",
            db_path=Path("/missing/knowledge.sqlite3"),
        )
        self.assertIn("Data-structure selection reference", result)
        self.assertIn("expected O(1)", result)
        self.assertIn("O(V+E)", result)

    def test_correctness_and_complexity_reference_is_retrieved(self):
        result = retrieve_technical_knowledge(
            "Give a proof of correctness with loop invariant and amortized analysis",
            db_path=Path("/missing/knowledge.sqlite3"),
        )
        self.assertIn("Correctness and complexity discipline", result)
        self.assertIn("loop invariant", result)
        self.assertIn("well-founded measure", result)

    def test_software_engineering_reference_is_retrieved(self):
        result = retrieve_technical_knowledge(
            "Refactor this module using clean architecture and dependency injection",
            db_path=Path("/missing/knowledge.sqlite3"),
        )
        self.assertIn("Software-engineering implementation standard", result)
        self.assertIn("backward compatibility", result)

    def test_testing_and_debugging_reference_is_retrieved(self):
        result = retrieve_technical_knowledge(
            "Add property-based tests, fuzzing, and regression tests for edge cases",
            db_path=Path("/missing/knowledge.sqlite3"),
        )
        self.assertIn("Testing and debugging reference", result)
        self.assertIn("differential tests", result)


    def test_debugging_methodology_is_available_without_private_database(self):
        result = retrieve_technical_knowledge(
            "Debug this traceback, reproduce the bug, inspect logs and find the root cause",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("DW debugging methodology", result)
        self.assertIn("earliest incorrect state", result)
        self.assertIn("falsifiable hypothesis", result)
        self.assertIn("no-op candidate is not a patch-context mismatch", result)

    def test_noop_patch_rejection_retrieves_debugging_methodology(self):
        result = retrieve_technical_knowledge(
            "candidate contains no changed production implementation file",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("DW debugging methodology", result)
        self.assertIn("no-op candidate is not a patch-context mismatch", result)

    def test_indonesian_debugging_terms_retrieve_debugging_methodology(self):
        result = retrieve_technical_knowledge(
            "Telusuri error, reproduksi bug, cari akar masalah dan perbaiki",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("DW debugging methodology", result)
        self.assertIn("Reproduce before editing", result)

    def test_small_budget_returns_a_useful_domain_reference_prefix(self):
        result = retrieve_technical_knowledge(
            "Explain algorithm design",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=1800,
        )
        self.assertTrue(result)
        self.assertLessEqual(len(result), 1800)
        self.assertIn("Algorithm design reference", result)


    def test_indonesian_synonyms_retrieve_algorithm_and_graph_knowledge(self):
        result = retrieve_technical_knowledge(
            "Rancang algoritma jalur terpendek menggunakan struktur data",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("Algorithm design reference", result)
        self.assertIn("Data-structure selection reference", result)
        self.assertIn("Correctness and complexity discipline", result)

    def test_related_concepts_are_retrieved_for_short_algorithm_queries(self):
        result = retrieve_technical_knowledge(
            "algoritma",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("Algorithm design reference", result)
        self.assertIn("Data-structure selection reference", result)
        self.assertIn("Correctness and complexity discipline", result)

    def test_database_synonyms_retrieve_architecture_and_testing_context(self):
        result = retrieve_technical_knowledge(
            "Rancang basis data PostgreSQL",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("PostgreSQL engineering reference", result)
        self.assertIn("System architecture and design reference", result)
        self.assertIn("Testing and debugging reference", result)

    def test_local_store_search_uses_bilingual_synonyms(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            result = retrieve_technical_knowledge("Cari algoritma jalur terpendek", db_path=path)
            self.assertIn("Dijkstra shortest path", result)

    def test_multi_domain_reference_respects_character_budget(self):
        result = retrieve_technical_knowledge(
            "Design a graph algorithm using a trie, prove its loop invariant, and add fuzzing",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=2400,
        )
        self.assertLessEqual(len(result), 2400)
        self.assertIn("Algorithm design reference", result)

    def test_advanced_postgresql_engineering_reference_is_retrieved(self):
        result = retrieve_technical_knowledge(
            "Tune PostgreSQL MVCC vacuum autovacuum query planner and composite indexes",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("PostgreSQL engineering reference", result)
        self.assertIn("MVCC", result)
        self.assertIn("CREATE INDEX CONCURRENTLY", result)
        self.assertIn("cardinality", result)

    def test_system_architecture_reference_is_retrieved(self):
        result = retrieve_technical_knowledge(
            "Design a distributed system architecture with SLOs, service boundaries, and fault tolerance",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("System architecture and design reference", result)
        self.assertIn("modular monolith", result)
        self.assertIn("error-budget", result)
        self.assertIn("threat modeling", result)


if __name__ == "__main__":
    unittest.main()
