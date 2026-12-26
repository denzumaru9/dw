"""Authenticated encryption and migration tests for local knowledge storage."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.knowledge import KnowledgeError, KnowledgeStore


class Journal:
    def append(self, kind, payload):
        return 1


class KnowledgeEncryptionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.key = bytes(range(32))
        self.store = KnowledgeStore(self.root / "knowledge.sqlite3", Journal(), encryption_key=self.key)

    def test_content_is_ciphertext_at_rest_and_round_trips(self):
        marker = "DW-ENCRYPTED-CONTENT-TEST-9173"
        self.store.remember(marker, category="test", provenance="synthetic fixture", owner_consented=True)
        item_id = self.store.export()[0]["id"]
        with sqlite3.connect(self.store.path) as db:
            stored = db.execute("SELECT content FROM knowledge_items WHERE id=?", (item_id,)).fetchone()[0]
        self.assertTrue(stored.startswith("dwenc:v1:"))
        self.assertNotIn(marker, stored)
        reopened = KnowledgeStore(self.store.path, Journal(), encryption_key=self.key)
        self.assertEqual(marker, reopened.search(marker)[0]["content"])

    def test_wrong_key_fails_closed(self):
        self.store.remember("encrypted note", category="test", provenance="fixture", owner_consented=True)
        with self.assertRaisesRegex(KnowledgeError, "configured key"):
            KnowledgeStore(self.store.path, Journal(), encryption_key=b"x" * 32)

    def test_legacy_plaintext_is_migrated_without_losing_content(self):
        import hashlib
        path = self.root / "legacy.sqlite3"
        content = "legacy owner-approved note"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
            )""")
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("legacy-1", "engineering", content, "[]", "legacy-doc",
                 hashlib.sha256(content.encode()).hexdigest(), 100.0, None),
            )
        path.chmod(0o600)
        migrated = KnowledgeStore(path, Journal(), encryption_key=self.key)
        self.assertEqual(content, migrated.export()[0]["content"])
        with sqlite3.connect(path) as db:
            stored = db.execute("SELECT content FROM knowledge_items WHERE id='legacy-1'").fetchone()[0]
        self.assertTrue(stored.startswith("dwenc:v1:"))
        self.assertNotIn(content, stored)

    def test_legacy_digest_mismatch_blocks_migration(self):
        path = self.root / "bad-legacy.sqlite3"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
            )""")
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                ("legacy-2", "engineering", "changed note", "[]", "legacy-doc",
                 "0" * 64, 100.0, None),
            )
        path.chmod(0o600)
        with self.assertRaisesRegex(KnowledgeError, "Legacy knowledge integrity"):
            KnowledgeStore(path, Journal(), encryption_key=self.key)
        with sqlite3.connect(path) as db:
            stored = db.execute("SELECT content FROM knowledge_items WHERE id='legacy-2'").fetchone()[0]
        self.assertEqual("changed note", stored)

    def test_missing_key_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "encryption is required"):
            KnowledgeStore(self.root / "missing-key.sqlite3", Journal(), encryption_key="")

if __name__ == "__main__":
    unittest.main()
