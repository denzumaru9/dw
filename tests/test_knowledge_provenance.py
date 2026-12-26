"""Regression tests for item-level source provenance and legacy migration."""
import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.knowledge import KnowledgeStore


class Journal:
    def __init__(self):
        self.events = []
    def append(self, kind, payload):
        self.events.append((kind, payload))
        return len(self.events)


class KnowledgeProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.journal = Journal()
        self.store = KnowledgeStore(self.root / "knowledge.sqlite3", self.journal, encryption_key=bytes(range(32)))

    def test_source_id_version_and_confidence_survive_retrieval_and_export(self):
        item_id = self.store.remember(
            "DW orchestration contract", category="engineering",
            provenance="docs/architecture.md", owner_consented=True,
            source_id="docs:architecture", source_version="commit:abc123",
            confidence=0.91,
        )
        item = self.store.search_relevant("DW orchestration contract", limit=1)[0]
        self.assertEqual(item["id"], item_id)
        self.assertEqual(item["source_id"], "docs:architecture")
        self.assertEqual(item["source_version"], "commit:abc123")
        self.assertEqual(item["confidence"], 0.91)
        exported = self.store.export(limit=1)[0]
        self.assertEqual(exported["source_id"], "docs:architecture")
        event = next(payload for kind, payload in self.journal.events if kind == "knowledge_item_saved")
        self.assertEqual(event["owner_scope"], "local-owner")
        self.assertTrue(event["owner_consented"])
        self.assertNotIn("docs:architecture", repr(event))
        self.assertNotIn("commit:abc123", repr(event))
        self.assertNotIn("0.91", repr(event))
        self.assertNotIn("content", event)

    def test_legacy_schema_migration_assigns_configured_owner_scope(self):
        path = self.root / "legacy-owner-scope.sqlite3"
        content = "legacy owner-scoped note"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
            )""")
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("legacy-owner-scope", "engineering", content, "[]", "legacy-doc",
                 hashlib.sha256(content.encode()).hexdigest(), 100.0, None),
            )
        path.chmod(0o600)
        scoped = KnowledgeStore(
            path, self.journal, encryption_key=bytes(range(32)),
            owner_scope="migration-owner",
        )
        item = scoped.export(limit=1)[0]
        self.assertEqual("migration-owner", item["owner_scope"])
        self.assertTrue(item["owner_consented"])
        self.assertEqual(content, item["content"])

    def test_confidence_outside_unit_interval_is_rejected(self):
        for confidence in (-0.1, 1.1, True, "high"):
            with self.subTest(confidence=confidence), self.assertRaises(ValueError):
                self.store.remember(
                    "valid note", category="engineering", provenance="source",
                    owner_consented=True, confidence=confidence,
                )

    def test_existing_schema_is_migrated_without_losing_items(self):
        path = self.root / "legacy.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
            )""")
            legacy_digest = hashlib.sha256(b"old note").hexdigest()
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("legacy-id", "engineering", "old note", "[]", "legacy-doc",
                 legacy_digest, 100.0, None),
            )
        path.chmod(0o600)
        store = KnowledgeStore(path, self.journal, encryption_key=bytes(range(32)))
        item = store.export(limit=1)[0]
        self.assertEqual(item["id"], "legacy-id")
        self.assertEqual(item["source_id"], "legacy:" + legacy_digest[:16])
        self.assertEqual(item["source_version"], "legacy")
        self.assertEqual(item["confidence"], 0.5)
        self.assertEqual(item["owner_scope"], "local-owner")
        self.assertTrue(item["owner_consented"])


if __name__ == "__main__":
    unittest.main()
