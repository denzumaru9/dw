from pathlib import Path
import base64
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from dw_engine.knowledge import KnowledgeError, KnowledgeStore
from dw_engine.knowledge_retrieval import hybrid_relevance_score, retrieve_technical_knowledge

_TEST_KEY = bytes(range(32))


class Journal:
    def append(self, kind, payload):
        return 1

class KnowledgeRetrievalTests(unittest.TestCase):
    def setUp(self):
        encoded_key = base64.urlsafe_b64encode(_TEST_KEY).decode("ascii")
        self.env_patch = patch.dict(os.environ, {
            "DW_KNOWLEDGE_ENCRYPTION_KEY": encoded_key,
            "DW_KNOWLEDGE_OWNER_SCOPE": "local-owner",
        })
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def make_store(self, root):
        path = root / "dw_knowledge.sqlite3"
        store = KnowledgeStore(path, Journal(), encryption_key=_TEST_KEY)
        store.remember(
            "For C++ syntax checks use g++ -std=c++17 -fsyntax-only.",
            category="engineering",
            tags=["cpp", "compiler"],
            provenance="verified CI benchmark",
            owner_consented=True,
        )
        store.remember(
            "Dijkstra shortest path uses a min-priority queue.",
            category="algorithms",
            tags=["graph", "algorithm", "shortest path"],
            provenance="verified algorithm assessment",
            owner_consented=True,
        )
        return path


    def test_hybrid_score_matches_indonesian_paraphrase_without_exact_keyword_overlap(self):
        score = hybrid_relevance_score(
            "Berapa durasi sampai balasan diterima?",
            "Proses uji dari terkirim hingga jawaban memakan waktu 43 detik.",
        )
        self.assertGreaterEqual(score["lexical"], 0.20)
        self.assertGreater(score["score"], 0.20)
        self.assertGreaterEqual(score["semantic"], 0.0)

    def test_hybrid_score_is_bounded_and_deterministic(self):
        first = hybrid_relevance_score("waktu respons sistem", "durasi jawaban runtime")
        second = hybrid_relevance_score("waktu respons sistem", "durasi jawaban runtime")
        self.assertEqual(first, second)
        self.assertGreaterEqual(first["score"], 0.0)
        self.assertLessEqual(first["score"], 1.0)

    def test_unrelated_text_has_low_hybrid_score(self):
        score = hybrid_relevance_score(
            "Cloudflare D1 stores terminal history",
            "The school timetable lists Monday activities",
        )
        self.assertLess(score["score"], 0.20)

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
                item_id = db.execute(
                    "SELECT id FROM knowledge_items ORDER BY created_at LIMIT 1"
                ).fetchone()[0]
                db.execute(
                    "UPDATE knowledge_items SET content=? WHERE id=?",
                    ("DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY", item_id),
                )
            result = retrieve_technical_knowledge(
                "DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY", db_path=path
            )
            self.assertNotIn("DW-ORBIT-TAMPERED-KNOWLEDGE-ENTRY", result)
            self.assertNotIn("g++ -std=c++17", result)

    def test_tampered_metadata_is_not_retrieved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            with sqlite3.connect(path) as db:
                item_id = db.execute(
                    "SELECT id FROM knowledge_items ORDER BY created_at LIMIT 1"
                ).fetchone()[0]
                db.execute(
                    "UPDATE knowledge_items SET metadata_enc=? WHERE id=?",
                    ("dwenc:v1:tampered-metadata", item_id),
                )
            result = retrieve_technical_knowledge("C++ compiler validator", db_path=path)
            self.assertNotIn("g++ -std=c++17", result)

    def test_retrieval_filters_by_owner_scope_before_search(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            other = KnowledgeStore(
                path, Journal(), encryption_key=_TEST_KEY, owner_scope="another-owner"
            )
            marker = "DW-OWNER-SCOPE-ISOLATION-KEYWORD-6381"
            other.remember(
                marker, category="private", provenance="other owner fixture",
                owner_consented=True,
            )
            local_result = retrieve_technical_knowledge(marker, db_path=path)
            self.assertNotIn(marker, local_result)
            with patch.dict(os.environ, {"DW_KNOWLEDGE_OWNER_SCOPE": "another-owner"}):
                scoped_result = retrieve_technical_knowledge(marker, db_path=path)
            self.assertIn(marker, scoped_result)

    def test_retrieval_filters_nonconsented_rows_before_decryption(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            with sqlite3.connect(path) as db:
                db.execute("UPDATE knowledge_items SET owner_consented=0")
            result = retrieve_technical_knowledge("C++ compiler validator", db_path=path)
            self.assertNotIn("g++ -std=c++17", result)

    def test_wrong_key_falls_back_without_exposing_private_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            wrong_key = base64.urlsafe_b64encode(b"x" * 32).decode("ascii")
            with patch.dict(os.environ, {"DW_KNOWLEDGE_ENCRYPTION_KEY": wrong_key}):
                result = retrieve_technical_knowledge("C++ compiler validator", db_path=path)
            self.assertNotIn("g++ -std=c++17", result)

    def test_missing_key_falls_back_without_exposing_private_knowledge(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            with patch.dict(os.environ, {"DW_KNOWLEDGE_ENCRYPTION_KEY": ""}):
                result = retrieve_technical_knowledge("C++ compiler validator", db_path=path)
            self.assertNotIn("g++ -std=c++17", result)

    def test_one_invalid_encrypted_record_does_not_hide_other_valid_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            with sqlite3.connect(path) as db:
                item_id = db.execute(
                    "SELECT id FROM knowledge_items ORDER BY created_at LIMIT 1"
                ).fetchone()[0]
                db.execute(
                    "UPDATE knowledge_items SET content=? WHERE id=?",
                    ("tampered-ciphertext", item_id),
                )
            result = retrieve_technical_knowledge("Dijkstra shortest path", db_path=path)
            self.assertIn("Dijkstra shortest path uses a min-priority queue", result)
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


    def test_limit_rejects_out_of_range_and_non_integer_values(self):
        for limit in (0, 11, True, 1.5, "2"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                retrieve_technical_knowledge(
                    "Python coding",
                    db_path=Path("/missing/knowledge.sqlite3"),
                    limit=limit,
                )

    def test_character_budget_rejects_out_of_range_and_non_integer_values(self):
        for max_chars in (499, 12001, True, 1.5, "1000"):
            with self.subTest(max_chars=max_chars), self.assertRaises(ValueError):
                retrieve_technical_knowledge(
                    "Python coding",
                    db_path=Path("/missing/knowledge.sqlite3"),
                    max_chars=max_chars,
                )

    def test_symlinked_database_file_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = self.make_store(root)
            link = root / "linked-knowledge.sqlite3"
            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            result = retrieve_technical_knowledge(
                "C++ compiler validator", db_path=link
            )
            self.assertNotIn("g++ -std=c++17", result)

    def test_database_inside_symlinked_parent_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target_dir = root / "real"
            target_dir.mkdir()
            target_dir.chmod(0o700)
            target = self.make_store(target_dir)
            linked_dir = root / "linked"
            try:
                linked_dir.symlink_to(target_dir, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"directory symlink creation unavailable: {exc}")
            result = retrieve_technical_knowledge(
                "C++ compiler validator",
                db_path=linked_dir / target.name,
            )
            self.assertNotIn("g++ -std=c++17", result)

    def test_database_inside_nested_symlinked_ancestor_is_not_read(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            real_root = root / "real"
            nested = real_root / "private" / "nested"
            nested.mkdir(parents=True)
            nested.chmod(0o700)
            nested.parent.chmod(0o700)
            target = self.make_store(nested)
            linked_root = root / "linked-root"
            try:
                linked_root.symlink_to(real_root, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            result = retrieve_technical_knowledge(
                "C++ compiler validator",
                db_path=linked_root / "private" / "nested" / target.name,
            )
            self.assertNotIn("g++ -std=c++17", result)

    def test_store_rejects_symlink_in_non_immediate_ancestor(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            real_root = root / "real"
            nested = real_root / "private" / "nested"
            nested.mkdir(parents=True)
            nested.chmod(0o700)
            nested.parent.chmod(0o700)
            linked_root = root / "linked-root"
            try:
                linked_root.symlink_to(real_root, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            with self.assertRaises(KnowledgeError):
                KnowledgeStore(
                    linked_root / "private" / "nested" / "new-knowledge.sqlite3",
                    Journal(), encryption_key=_TEST_KEY,
                )
            self.assertFalse((nested / "new-knowledge.sqlite3").exists())

    def test_store_rejects_parent_traversal_components(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            unsafe = root / "private" / ".." / "escaped.sqlite3"
            with self.assertRaises(KnowledgeError):
                KnowledgeStore(unsafe, Journal(), encryption_key=_TEST_KEY)


    def test_store_rechecks_database_file_symlink_on_every_connection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            managed_path = root / "managed.sqlite3"
            target_path = root / "target.sqlite3"
            store = KnowledgeStore(managed_path, Journal(), encryption_key=_TEST_KEY)
            KnowledgeStore(target_path, Journal(), encryption_key=_TEST_KEY)
            managed_path.unlink()
            try:
                managed_path.symlink_to(target_path)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            with self.assertRaises(KnowledgeError):
                store.search("keyword")

    def test_store_rechecks_ancestor_symlink_on_every_connection(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = root / "private"
            original.mkdir()
            original.chmod(0o700)
            db_path = original / "knowledge.sqlite3"
            store = KnowledgeStore(db_path, Journal(), encryption_key=_TEST_KEY)
            moved = root / "moved"
            original.rename(moved)
            try:
                original.symlink_to(moved, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest(f"symlink creation unavailable: {exc}")
            with self.assertRaises(KnowledgeError):
                store.search("keyword")

    def test_duplicate_knowledge_content_is_deduplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dw_knowledge.sqlite3"
            store = KnowledgeStore(path, Journal(), encryption_key=_TEST_KEY)
            content = "DW terminal retrieval uses owner scoped encrypted memory evidence."
            for source_id in ("duplicate-import-a", "duplicate-import-b"):
                store.remember(
                    content, category="architecture", tags=["DW", "memory"],
                    provenance="owner approved fixture", owner_consented=True,
                    source_id=source_id, source_version="1",
                )
            result = retrieve_technical_knowledge("DW terminal retrieval memory evidence", db_path=path)
            self.assertEqual(result.count(content), 1)

    def test_conflicting_versions_of_same_source_are_explicitly_surfaced(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "dw_knowledge.sqlite3"
            store = KnowledgeStore(path, Journal(), encryption_key=_TEST_KEY)
            for version, content in (
                ("1", "DW terminal retrieval selects deterministic lexical memory evidence."),
                ("2", "DW terminal retrieval selects neural semantic memory evidence."),
            ):
                store.remember(
                    content, category="architecture", tags=["DW", "terminal", "retrieval"],
                    provenance="owner approved versioned fixture", owner_consented=True,
                    source_id="terminal-retrieval-policy", source_version=version,
                )
            result = retrieve_technical_knowledge("DW terminal retrieval memory evidence", db_path=path)
            self.assertIn("POTENTIAL SOURCE CONFLICT", result)
            self.assertIn("versions [1, 2]", result)
            self.assertIn("version=1", result)
            self.assertIn("version=2", result)

    def test_explicit_consent_revocation_blocks_technical_retrieval(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            store = KnowledgeStore(path, Journal(), encryption_key=_TEST_KEY)
            marker = "DW-REVOKED-TECHNICAL-RETRIEVAL-KEYWORD-7251"
            item_id = store.remember(
                marker,
                category="engineering",
                tags=["revocation", "retrieval"],
                provenance="synthetic consent-revocation fixture",
                owner_consented=True,
            )

            self.assertIn(marker, retrieve_technical_knowledge(marker, db_path=path))
            self.assertTrue(store.revoke_consent(item_id))

            result = retrieve_technical_knowledge(marker, db_path=path)
            self.assertNotIn(marker, result)
            self.assertNotIn("synthetic consent-revocation fixture", result)

    def test_expired_owner_knowledge_is_not_retrieved(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self.make_store(Path(directory))
            marker = "DW-EXPIRED-OWNER-KNOWLEDGE-KEYWORD-9417"
            store = KnowledgeStore(path, Journal(), encryption_key=_TEST_KEY)
            item_id = store.remember(
                marker,
                category="engineering",
                tags=["expiration", "retrieval"],
                provenance="synthetic expired-record fixture",
                owner_consented=True,
            )
            with sqlite3.connect(path) as db:
                db.execute("UPDATE knowledge_items SET expires_at=1 WHERE id=?", (item_id,))

            result = retrieve_technical_knowledge(marker, db_path=path)
            self.assertNotIn(marker, result)
            self.assertNotIn("synthetic expired-record fixture", result)


    def test_six_module_learning_curriculum_is_retrieved_without_private_database(self):
        result = retrieve_technical_knowledge(
            "continual learning curriculum",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("DW learning engineering reference", result)
        self.assertIn("Training pipeline", result)
        self.assertIn("held-out data", result)
        self.assertIn("BM25", result)
        self.assertIn("catastrophic forgetting", result)
        self.assertIn("provenance", result)
        self.assertIn("falsifiable question", result)

    def test_indonesian_learning_terms_retrieve_learning_curriculum(self):
        result = retrieve_technical_knowledge(
            "Tanamkan pembelajaran mesin, pelatihan model, evaluasi model, dan pembelajaran berkelanjutan",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("DW learning engineering reference", result)
        self.assertIn("DATA + CONSENT", result)
        self.assertIn("reject/rollback", result)

    def test_learning_reference_does_not_claim_training_is_already_implemented(self):
        result = retrieve_technical_knowledge(
            "Build a reproducible training loop and checkpoint manager for fine-tuning",
            db_path=Path("/missing/knowledge.sqlite3"),
            max_chars=8000,
        )
        self.assertIn("Never claim a module is implemented merely because it appears in a curriculum", result)
        self.assertIn("immutable checkpoints", result)

if __name__ == "__main__":
    unittest.main()
