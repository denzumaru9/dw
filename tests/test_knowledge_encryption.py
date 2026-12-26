"""Authenticated encryption and migration tests for local knowledge content and metadata."""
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

    def test_descriptive_metadata_is_ciphertext_at_rest_and_round_trips(self):
        category = "PRIVATE-CATEGORY-MARKER-421"
        tag = "private-tag-marker"
        provenance = "PRIVATE-PROVENANCE-MARKER-872"
        source_id = "PRIVATE-SOURCE-ID-MARKER"
        self.store.remember(
            "safe knowledge body",
            category=category,
            tags=[tag],
            provenance=provenance,
            source_id=source_id,
            source_version="private-version-marker",
            owner_consented=True,
        )
        item = self.store.export()[0]
        self.assertEqual(category, item["category"])
        self.assertEqual([tag], item["tags"])
        self.assertEqual(provenance, item["provenance"])
        self.assertEqual(source_id, item["source_id"])
        with sqlite3.connect(self.store.path) as db:
            row = db.execute(
                "SELECT category,tags_json,provenance,source_id,source_version,metadata_enc "
                "FROM knowledge_items WHERE id=?",
                (item["id"],),
            ).fetchone()
        self.assertEqual(("", "[]", "", "", ""), row[:5])
        self.assertTrue(row[5].startswith("dwenc:v1:"))
        self.assertNotIn(category, row[5])
        self.assertNotIn(tag, row[5])
        self.assertNotIn(provenance, row[5])
        self.assertNotIn(source_id, row[5])

    def test_metadata_ciphertext_tampering_fails_closed(self):
        import base64
        self.store.remember(
            "metadata tamper fixture", category="test",
            provenance="metadata tamper source", owner_consented=True,
        )
        item_id = self.store.export()[0]["id"]
        with sqlite3.connect(self.store.path) as db:
            stored = db.execute(
                "SELECT metadata_enc FROM knowledge_items WHERE id=?", (item_id,)
            ).fetchone()[0]
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v1:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v1:" + base64.urlsafe_b64encode(payload).decode("ascii")
            db.execute("UPDATE knowledge_items SET metadata_enc=? WHERE id=?", (tampered, item_id))
        with self.assertRaisesRegex(KnowledgeError, "metadata decryption"):
            self.store.export()

    def test_metadata_ciphertext_cannot_be_moved_between_records(self):
        self.store.remember("metadata first fixture", category="first", provenance="source-first", owner_consented=True)
        self.store.remember("metadata second fixture", category="second", provenance="source-second", owner_consented=True)
        with sqlite3.connect(self.store.path) as db:
            rows = db.execute("SELECT id,metadata_enc FROM knowledge_items ORDER BY created_at").fetchall()
            first_id, first_metadata = rows[0]
            second_id, second_metadata = rows[1]
            db.execute("UPDATE knowledge_items SET metadata_enc=? WHERE id=?", (second_metadata, first_id))
            db.execute("UPDATE knowledge_items SET metadata_enc=? WHERE id=?", (first_metadata, second_id))
        with self.assertRaisesRegex(KnowledgeError, "metadata decryption"):
            self.store.export()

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
        migrated_item = migrated.export()[0]
        self.assertEqual("engineering", migrated_item["category"])
        self.assertEqual("legacy-doc", migrated_item["provenance"])
        with sqlite3.connect(path) as db:
            metadata_row = db.execute(
                "SELECT category,tags_json,provenance,metadata_enc FROM knowledge_items WHERE id='legacy-1'"
            ).fetchone()
        self.assertEqual(("", "[]", ""), metadata_row[:3])
        self.assertTrue(metadata_row[3].startswith("dwenc:v1:"))

    def test_content_only_encrypted_database_migrates_plaintext_metadata(self):
        import hashlib
        path = self.root / "content-only-encrypted.sqlite3"
        item_id = "content-only-encrypted-1"
        content = "existing encrypted content with legacy plaintext metadata"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL,
                source_id TEXT NOT NULL DEFAULT '', source_version TEXT NOT NULL DEFAULT 'legacy',
                confidence REAL NOT NULL DEFAULT 0.5, owner_scope TEXT NOT NULL DEFAULT 'local-owner',
                owner_consented INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    item_id, "engineering",
                    self.store._cipher.encrypt(item_id, content),
                    '["compiler","migration"]', "legacy plaintext provenance",
                    hashlib.sha256(content.encode()).hexdigest(), 100.0, None,
                    "docs:legacy", "revision-7", 0.87, "local-owner", 1,
                ),
            )
        path.chmod(0o600)
        migrated = KnowledgeStore(path, Journal(), encryption_key=self.key)
        item = migrated.export(limit=1)[0]
        self.assertEqual(content, item["content"])
        self.assertEqual("engineering", item["category"])
        self.assertEqual(["compiler", "migration"], item["tags"])
        self.assertEqual("legacy plaintext provenance", item["provenance"])
        self.assertEqual("docs:legacy", item["source_id"])
        with sqlite3.connect(path) as db:
            row = db.execute(
                "SELECT category,tags_json,provenance,source_id,metadata_enc "
                "FROM knowledge_items WHERE id=?",
                (item_id,),
            ).fetchone()
        self.assertEqual(("", "[]", "", ""), row[:4])
        self.assertTrue(row[4].startswith("dwenc:v1:"))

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


    def test_ciphertext_tampering_fails_closed(self):
        import base64
        self.store.remember("tamper detection fixture", category="test", provenance="fixture", owner_consented=True)
        item_id = self.store.export()[0]["id"]
        with sqlite3.connect(self.store.path) as db:
            stored = db.execute("SELECT content FROM knowledge_items WHERE id=?", (item_id,)).fetchone()[0]
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v1:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v1:" + base64.urlsafe_b64encode(payload).decode("ascii")
            db.execute("UPDATE knowledge_items SET content=? WHERE id=?", (tampered, item_id))
        with self.assertRaisesRegex(KnowledgeError, "decryption failed"):
            self.store.search("tamper detection")

    def test_ciphertext_cannot_be_moved_between_records(self):
        self.store.remember("first encrypted fixture", category="test", provenance="fixture-a", owner_consented=True)
        self.store.remember("second encrypted fixture", category="test", provenance="fixture-b", owner_consented=True)
        with sqlite3.connect(self.store.path) as db:
            rows = db.execute("SELECT id,content FROM knowledge_items ORDER BY created_at").fetchall()
            self.assertEqual(2, len(rows))
            first_id, first_ciphertext = rows[0]
            second_id, second_ciphertext = rows[1]
            db.execute("UPDATE knowledge_items SET content=? WHERE id=?", (second_ciphertext, first_id))
            db.execute("UPDATE knowledge_items SET content=? WHERE id=?", (first_ciphertext, second_id))
        with self.assertRaisesRegex(KnowledgeError, "decryption failed"):
            self.store.export()

    def test_journal_contains_no_plaintext_knowledge(self):
        class RecordingJournal:
            def __init__(self):
                self.events = []
            def append(self, kind, payload):
                self.events.append((kind, payload))
                return len(self.events)

        journal = RecordingJournal()
        store = KnowledgeStore(self.root / "journal.sqlite3", journal, encryption_key=self.key)
        marker = "JOURNAL-PLAINTEXT-MUST-NOT-LEAK-4812"
        private_category = "JOURNAL-PRIVATE-CATEGORY-947"
        private_tag = "journal-private-tag"
        private_provenance = "JOURNAL-PRIVATE-PROVENANCE-264"
        private_source = "JOURNAL-PRIVATE-SOURCE-531"
        store.remember(
            marker, category=private_category, tags=[private_tag],
            provenance=private_provenance, source_id=private_source,
            owner_consented=True,
        )
        serialized = repr(journal.events)
        for private_value in (marker, private_category, private_tag, private_provenance, private_source):
            self.assertNotIn(private_value, serialized)
        self.assertIn("content_sha256", serialized)
        self.assertIn("owner_consented", serialized)

    def test_legacy_migration_rolls_back_all_content_if_any_row_is_invalid(self):
        import hashlib
        path = self.root / "partial-migration.sqlite3"
        valid_content = "valid first legacy row"
        invalid_content = "invalid second legacy row"
        with sqlite3.connect(path) as db:
            db.execute("""CREATE TABLE knowledge_items(
                id TEXT PRIMARY KEY, category TEXT NOT NULL, content TEXT NOT NULL,
                tags_json TEXT NOT NULL, provenance TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, created_at REAL NOT NULL, expires_at REAL
            )""")
            db.executemany(
                "INSERT INTO knowledge_items VALUES(?,?,?,?,?,?,?,?)",
                [
                    ("legacy-valid", "engineering", valid_content, "[]", "legacy-doc",
                     hashlib.sha256(valid_content.encode()).hexdigest(), 100.0, None),
                    ("legacy-invalid", "engineering", invalid_content, "[]", "legacy-doc",
                     "f" * 64, 101.0, None),
                ],
            )
        path.chmod(0o600)
        with self.assertRaisesRegex(KnowledgeError, "Legacy knowledge integrity"):
            KnowledgeStore(path, Journal(), encryption_key=self.key)
        with sqlite3.connect(path) as db:
            stored = dict(db.execute("SELECT id,content FROM knowledge_items"))
            metadata = dict(db.execute("SELECT id,metadata_enc FROM knowledge_items"))
            categories = dict(db.execute("SELECT id,category FROM knowledge_items"))
        self.assertEqual(valid_content, stored["legacy-valid"])
        self.assertEqual(invalid_content, stored["legacy-invalid"])
        self.assertEqual("", metadata["legacy-valid"])
        self.assertEqual("", metadata["legacy-invalid"])
        self.assertEqual("engineering", categories["legacy-valid"])


    def test_key_rotation_reencrypts_all_records_and_reopens_with_new_key(self):
        old_key = self.key
        new_key = bytes(reversed(range(32)))
        self.store.remember("rotation first fixture", category="test", provenance="fixture-a", owner_consented=True)
        self.store.remember("rotation second fixture", category="test", provenance="fixture-b", owner_consented=True)
        before = sorted(
            (item["content"], item["category"], tuple(item["tags"]), item["provenance"])
            for item in self.store.export()
        )
        self.assertEqual(2, self.store.rotate_encryption_key(new_key))
        after = sorted(
            (item["content"], item["category"], tuple(item["tags"]), item["provenance"])
            for item in self.store.export()
        )
        self.assertEqual(before, after)
        reopened = KnowledgeStore(self.store.path, Journal(), encryption_key=new_key)
        reopened_items = sorted(
            (item["content"], item["category"], tuple(item["tags"]), item["provenance"])
            for item in reopened.export()
        )
        self.assertEqual(before, reopened_items)
        with self.assertRaisesRegex(KnowledgeError, "configured key"):
            KnowledgeStore(self.store.path, Journal(), encryption_key=old_key)

    def test_key_rotation_is_atomic_when_existing_ciphertext_is_invalid(self):
        import base64
        self.store.remember("rotation valid fixture", category="test", provenance="fixture-a", owner_consented=True)
        self.store.remember("rotation damaged fixture", category="test", provenance="fixture-b", owner_consented=True)
        with sqlite3.connect(self.store.path) as db:
            rows = db.execute("SELECT id,content FROM knowledge_items ORDER BY id").fetchall()
            damaged_id, damaged_ciphertext = rows[-1]
            payload = bytearray(base64.urlsafe_b64decode(damaged_ciphertext[len("dwenc:v1:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v1:" + base64.urlsafe_b64encode(payload).decode("ascii")
            db.execute("UPDATE knowledge_items SET content=? WHERE id=?", (tampered, damaged_id))
            before = dict(db.execute("SELECT id,content FROM knowledge_items"))
        with self.assertRaisesRegex(KnowledgeError, "rotation stopped"):
            self.store.rotate_encryption_key(bytes(reversed(range(32))))
        with sqlite3.connect(self.store.path) as db:
            after = dict(db.execute("SELECT id,content FROM knowledge_items"))
        self.assertEqual(before, after)

    def test_key_rotation_audit_never_contains_key_or_plaintext(self):
        class RecordingJournal:
            def __init__(self):
                self.events = []
            def append(self, kind, payload):
                self.events.append((kind, payload))
                return len(self.events)

        journal = RecordingJournal()
        store = KnowledgeStore(self.root / "rotation-audit.sqlite3", journal, encryption_key=self.key)
        marker = "ROTATION-AUDIT-PLAINTEXT-DO-NOT-STORE-7139"
        new_key = bytes(reversed(range(32)))
        store.remember(marker, category="test", provenance="fixture", owner_consented=True)
        journal.events.clear()
        self.assertEqual(1, store.rotate_encryption_key(new_key))
        serialized = repr(journal.events)
        self.assertNotIn(marker, serialized)
        self.assertNotIn(repr(self.key), serialized)
        self.assertNotIn(repr(new_key), serialized)
        self.assertEqual(
            ["knowledge_encryption_key_rotation_started", "knowledge_encryption_key_rotated"],
            [event[0] for event in journal.events],
        )

if __name__ == "__main__":
    unittest.main()
