"""Authenticated encryption and migration tests for local knowledge content and metadata."""
import time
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
        self.assertTrue(stored.startswith("dwenc:v2:"))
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
        self.assertTrue(row[5].startswith("dwenc:v2:"))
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
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v2:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v2:" + base64.urlsafe_b64encode(payload).decode("ascii")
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
        self.assertTrue(stored.startswith("dwenc:v2:"))
        self.assertNotIn(content, stored)
        migrated_item = migrated.export()[0]
        self.assertEqual("engineering", migrated_item["category"])
        self.assertEqual("legacy-doc", migrated_item["provenance"])
        with sqlite3.connect(path) as db:
            metadata_row = db.execute(
                "SELECT category,tags_json,provenance,metadata_enc FROM knowledge_items WHERE id='legacy-1'"
            ).fetchone()
        self.assertEqual(("", "[]", ""), metadata_row[:3])
        self.assertTrue(metadata_row[3].startswith("dwenc:v2:"))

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
        self.assertTrue(row[4].startswith("dwenc:v2:"))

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
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v2:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v2:" + base64.urlsafe_b64encode(payload).decode("ascii")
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
            payload = bytearray(base64.urlsafe_b64decode(damaged_ciphertext[len("dwenc:v2:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v2:" + base64.urlsafe_b64encode(payload).decode("ascii")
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

    def test_content_digest_tampering_fails_closed_during_search(self):
        self.store.remember(
            "DIGEST-TAMPER-SEARCH-8421", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content_sha256=?",
                ("0" * 64,),
            )
        with self.assertRaisesRegex(KnowledgeError, "content integrity check failed"):
            self.store.search("DIGEST-TAMPER-SEARCH")

    def test_content_digest_tampering_fails_closed_during_export(self):
        self.store.remember(
            "DIGEST-TAMPER-EXPORT-8422", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content_sha256=?",
                ("f" * 64,),
            )
        with self.assertRaisesRegex(KnowledgeError, "content integrity check failed"):
            self.store.export()

    def test_owner_scope_change_excludes_item_from_search(self):
        item_id = self.store.remember(
            "OWNER-SCOPE-ISOLATION-8423", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_scope=? WHERE id=?",
                ("different-owner", item_id),
            )
        self.assertEqual([], self.store.search("OWNER-SCOPE-ISOLATION"))

    def test_owner_scope_change_excludes_item_from_export(self):
        item_id = self.store.remember(
            "OWNER-SCOPE-EXPORT-8424", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_scope=? WHERE id=?",
                ("different-owner", item_id),
            )
        self.assertEqual([], self.store.export())

    def test_revoked_consent_excludes_item_from_search(self):
        item_id = self.store.remember(
            "CONSENT-REVOKED-SEARCH-8425", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_consented=0 WHERE id=?",
                (item_id,),
            )
        self.assertEqual([], self.store.search("CONSENT-REVOKED-SEARCH"))

    def test_revoked_consent_excludes_item_from_export(self):
        item_id = self.store.remember(
            "CONSENT-REVOKED-EXPORT-8426", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_consented=0 WHERE id=?",
                (item_id,),
            )
        self.assertEqual([], self.store.export())

    def test_expired_item_is_excluded_from_search(self):
        item_id = self.store.remember(
            "EXPIRED-SEARCH-8427", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                (time.time() - 1, item_id),
            )
        self.assertEqual([], self.store.search("EXPIRED-SEARCH"))

    def test_expired_item_is_excluded_from_export(self):
        item_id = self.store.remember(
            "EXPIRED-EXPORT-8428", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                (time.time() - 1, item_id),
            )
        self.assertEqual([], self.store.export())

    def test_retention_prune_removes_only_the_current_owner_scope(self):
        local_id = self.store.remember(
            "LOCAL-EXPIRED-8429", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        other_store = KnowledgeStore(
            self.store.path, Journal(), encryption_key=self.key, owner_scope="other-owner"
        )
        other_id = other_store.remember(
            "OTHER-EXPIRED-8430", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.executemany(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                [(time.time() - 1, local_id), (time.time() - 1, other_id)],
            )
        self.assertEqual(1, self.store.prune_expired())
        with sqlite3.connect(self.store.path) as db:
            remaining = {row[0] for row in db.execute("SELECT id FROM knowledge_items")}
        self.assertNotIn(local_id, remaining)
        self.assertIn(other_id, remaining)

    def test_delete_is_idempotent_for_an_already_deleted_item(self):
        item_id = self.store.remember(
            "DELETE-IDEMPOTENCE-8431", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.delete(item_id))
        self.assertFalse(self.store.delete(item_id))

    def test_delete_cannot_remove_another_owner_scope_item(self):
        other_store = KnowledgeStore(
            self.store.path, Journal(), encryption_key=self.key, owner_scope="other-owner"
        )
        item_id = other_store.remember(
            "CROSS-SCOPE-DELETE-8432", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertFalse(self.store.delete(item_id))
        with sqlite3.connect(self.store.path) as db:
            count = db.execute(
                "SELECT COUNT(*) FROM knowledge_items WHERE id=? AND owner_scope=?",
                (item_id, "other-owner"),
            ).fetchone()[0]
        self.assertEqual(1, count)

    def test_delete_audit_contains_no_knowledge_plaintext(self):
        class RecordingJournal:
            def __init__(self):
                self.events = []
            def append(self, kind, payload):
                self.events.append((kind, payload))
                return len(self.events)

        journal = RecordingJournal()
        store = KnowledgeStore(
            self.root / "delete-audit.sqlite3", journal, encryption_key=self.key
        )
        marker = "DELETE-AUDIT-PRIVATE-CONTENT-8433"
        item_id = store.remember(
            marker, category="private-category",
            provenance="private-provenance", owner_consented=True,
        )
        journal.events.clear()
        self.assertTrue(store.delete(item_id))
        serialized = repr(journal.events)
        for private_value in (marker, "private-category", "private-provenance"):
            self.assertNotIn(private_value, serialized)
        self.assertEqual(
            ["knowledge_item_delete_requested", "knowledge_item_deleted"],
            [event[0] for event in journal.events],
        )


    def test_explicit_consent_revocation_updates_only_the_selected_record(self):
        item_id = self.store.remember(
            "CONSENT-REVOCATION-PRIMARY-9101", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        untouched_id = self.store.remember(
            "CONSENT-REVOCATION-SECONDARY-9102", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        with sqlite3.connect(self.store.path) as db:
            states = dict(db.execute(
                "SELECT id,owner_consented FROM knowledge_items WHERE id IN (?,?)",
                (item_id, untouched_id),
            ))
        self.assertEqual(0, states[item_id])
        self.assertEqual(1, states[untouched_id])

    def test_revoked_consent_is_excluded_from_basic_search(self):
        item_id = self.store.remember(
            "CONSENT-REVOCATION-SEARCH-9103", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        self.assertEqual([], self.store.search("CONSENT-REVOCATION-SEARCH"))

    def test_revoked_consent_is_excluded_from_relevance_search(self):
        item_id = self.store.remember(
            "CONSENT-REVOCATION-RELEVANCE-9104", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        self.assertEqual([], self.store.search_relevant("CONSENT-REVOCATION-RELEVANCE"))

    def test_revoked_consent_is_excluded_from_export(self):
        item_id = self.store.remember(
            "CONSENT-REVOCATION-EXPORT-9105", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        self.assertNotIn(item_id, {item["id"] for item in self.store.export()})

    def test_repeated_consent_revocation_is_idempotent(self):
        item_id = self.store.remember(
            "CONSENT-REVOCATION-IDEMPOTENT-9106", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        self.assertFalse(self.store.revoke_consent(item_id))

    def test_consent_revocation_returns_false_for_unknown_valid_uuid(self):
        self.assertFalse(
            self.store.revoke_consent("00000000-0000-4000-8000-000000000999")
        )

    def test_consent_revocation_rejects_invalid_item_identifier(self):
        with self.assertRaisesRegex(ValueError, "valid knowledge item id"):
            self.store.revoke_consent("../not-an-item")

    def test_consent_revocation_cannot_change_another_owner_scope(self):
        other_store = KnowledgeStore(
            self.store.path, Journal(), encryption_key=self.key, owner_scope="other-owner"
        )
        item_id = other_store.remember(
            "CONSENT-OTHER-OWNER-9107", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertFalse(self.store.revoke_consent(item_id))
        self.assertEqual(1, len(other_store.search("CONSENT-OTHER-OWNER")))

    def test_consent_revocation_audit_contains_only_safe_metadata(self):
        class RecordingJournal:
            def __init__(self):
                self.events = []
            def append(self, kind, payload):
                self.events.append((kind, payload))
                return len(self.events)

        journal = RecordingJournal()
        store = KnowledgeStore(
            self.root / "consent-audit.sqlite3", journal, encryption_key=self.key
        )
        marker = "CONSENT-AUDIT-PRIVATE-CONTENT-9108"
        category = "CONSENT-AUDIT-PRIVATE-CATEGORY"
        provenance = "CONSENT-AUDIT-PRIVATE-PROVENANCE"
        item_id = store.remember(
            marker, category=category, provenance=provenance, owner_consented=True
        )
        journal.events.clear()
        self.assertTrue(store.revoke_consent(item_id))
        serialized = repr(journal.events)
        for private_value in (marker, category, provenance):
            self.assertNotIn(private_value, serialized)
        self.assertEqual(
            ["knowledge_consent_revocation_requested", "knowledge_consent_revoked"],
            [event[0] for event in journal.events],
        )
        for _, payload in journal.events:
            self.assertEqual({"item_id", "content_sha256", "owner_scope"}, set(payload))

    def test_request_audit_failure_leaves_consent_unchanged(self):
        class FailingJournal:
            def __init__(self):
                self.fail_kind = None
                self.events = []
            def append(self, kind, payload):
                if kind == self.fail_kind:
                    raise OSError("synthetic journal failure")
                self.events.append((kind, payload))
                return len(self.events)

        journal = FailingJournal()
        store = KnowledgeStore(
            self.root / "consent-request-failure.sqlite3", journal, encryption_key=self.key
        )
        item_id = store.remember(
            "CONSENT-REQUEST-FAILURE-9109", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        journal.fail_kind = "knowledge_consent_revocation_requested"
        with self.assertRaises(OSError):
            store.revoke_consent(item_id)
        with sqlite3.connect(store.path) as db:
            consent = db.execute(
                "SELECT owner_consented FROM knowledge_items WHERE id=?", (item_id,)
            ).fetchone()[0]
        self.assertEqual(1, consent)
        self.assertEqual(1, len(store.search("CONSENT-REQUEST-FAILURE")))

    def test_completion_audit_failure_reports_already_revoked_consent(self):
        class FailingJournal:
            def __init__(self):
                self.fail_kind = None
                self.events = []
            def append(self, kind, payload):
                if kind == self.fail_kind:
                    raise OSError("synthetic journal failure")
                self.events.append((kind, payload))
                return len(self.events)

        journal = FailingJournal()
        store = KnowledgeStore(
            self.root / "consent-completion-failure.sqlite3", journal, encryption_key=self.key
        )
        item_id = store.remember(
            "CONSENT-COMPLETION-FAILURE-9110", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        journal.fail_kind = "knowledge_consent_revoked"
        with self.assertRaisesRegex(KnowledgeError, "consent was revoked"):
            store.revoke_consent(item_id)
        with sqlite3.connect(store.path) as db:
            consent = db.execute(
                "SELECT owner_consented FROM knowledge_items WHERE id=?", (item_id,)
            ).fetchone()[0]
        self.assertEqual(0, consent)
        self.assertEqual([], store.search("CONSENT-COMPLETION-FAILURE"))
        self.assertEqual(
            ["knowledge_item_saved", "knowledge_consent_revocation_requested"],
            [event[0] for event in journal.events],
        )

    def test_consent_revocation_does_not_delete_encrypted_record(self):
        item_id = self.store.remember(
            "CONSENT-RECORD-REMAINS-9111", category="test",
            provenance="synthetic fixture", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(item_id))
        with sqlite3.connect(self.store.path) as db:
            row = db.execute(
                "SELECT content,owner_consented FROM knowledge_items WHERE id=?",
                (item_id,),
            ).fetchone()
        self.assertTrue(row[0].startswith("dwenc:v2:"))
        self.assertEqual(0, row[1])


    def test_integrity_audit_accepts_an_empty_store(self):
        self.assertEqual(self.store.verify_integrity(), 0)

    def test_integrity_audit_includes_revoked_and_expired_records(self):
        active_id = self.store.remember(
            "active integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        revoked_id = self.store.remember(
            "revoked integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        expired_id = self.store.remember(
            "expired integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(revoked_id))
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                (time.time() - 1, expired_id),
            )
        self.assertEqual(self.store.verify_integrity(), 3)
        self.assertEqual([item["id"] for item in self.store.export()], [active_id])

    def test_integrity_audit_is_scoped_to_the_current_owner(self):
        item_id = self.store.remember(
            "owner-scoped integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_scope=? WHERE id=?",
                ("other-owner", item_id),
            )
        self.assertEqual(self.store.verify_integrity(), 0)
        other_owner = KnowledgeStore(
            self.store.path, Journal(), encryption_key=self.key,
            owner_scope="other-owner",
        )
        self.assertEqual(other_owner.verify_integrity(), 1)

    def test_integrity_audit_rejects_content_ciphertext_tampering(self):
        import base64
        self.store.remember(
            "content integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            item_id, stored = db.execute(
                "SELECT id,content FROM knowledge_items"
            ).fetchone()
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v2:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v2:" + base64.urlsafe_b64encode(payload).decode("ascii")
            db.execute(
                "UPDATE knowledge_items SET content=? WHERE id=?",
                (tampered, item_id),
            )
        with self.assertRaisesRegex(KnowledgeError, "content authentication"):
            self.store.verify_integrity()

    def test_integrity_audit_rejects_content_digest_tampering(self):
        self.store.remember(
            "digest integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute("UPDATE knowledge_items SET content_sha256=?", ("0" * 64,))
        with self.assertRaisesRegex(KnowledgeError, "content digest"):
            self.store.verify_integrity()

    def test_integrity_audit_rejects_metadata_ciphertext_tampering(self):
        import base64
        self.store.remember(
            "metadata integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            item_id, stored = db.execute(
                "SELECT id,metadata_enc FROM knowledge_items"
            ).fetchone()
            payload = bytearray(base64.urlsafe_b64decode(stored[len("dwenc:v2:"):]))
            payload[-1] ^= 1
            tampered = "dwenc:v2:" + base64.urlsafe_b64encode(payload).decode("ascii")
            db.execute(
                "UPDATE knowledge_items SET metadata_enc=? WHERE id=?",
                (tampered, item_id),
            )
        with self.assertRaisesRegex(KnowledgeError, "metadata authentication"):
            self.store.verify_integrity()

    def test_integrity_audit_rejects_metadata_moved_between_records(self):
        self.store.remember(
            "metadata audit first", category="first",
            provenance="source-first", owner_consented=True,
        )
        self.store.remember(
            "metadata audit second", category="second",
            provenance="source-second", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            rows = db.execute(
                "SELECT id,metadata_enc FROM knowledge_items ORDER BY id"
            ).fetchall()
            first_id, first_metadata = rows[0]
            second_id, second_metadata = rows[1]
            db.execute(
                "UPDATE knowledge_items SET metadata_enc=? WHERE id=?",
                (second_metadata, first_id),
            )
            db.execute(
                "UPDATE knowledge_items SET metadata_enc=? WHERE id=?",
                (first_metadata, second_id),
            )
        with self.assertRaisesRegex(KnowledgeError, "metadata authentication"):
            self.store.verify_integrity()

    def test_integrity_audit_rejects_invalid_consent_state(self):
        self.store.remember(
            "consent integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute("UPDATE knowledge_items SET owner_consented=2")
        with self.assertRaisesRegex(KnowledgeError, "consent integrity"):
            self.store.verify_integrity()

    def test_integrity_audit_rejects_plaintext_content_rows(self):
        self.store.remember(
            "plaintext integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content=?",
                ("plaintext integrity fixture",),
            )
        with self.assertRaisesRegex(KnowledgeError, "content authentication"):
            self.store.verify_integrity()

    def test_integrity_audit_does_not_mutate_verified_rows(self):
        self.store.remember(
            "read only integrity fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            before = db.execute(
                "SELECT id,content,content_sha256,owner_scope,owner_consented,metadata_enc "
                "FROM knowledge_items"
            ).fetchall()
        self.assertEqual(self.store.verify_integrity(), 1)
        with sqlite3.connect(self.store.path) as db:
            after = db.execute(
                "SELECT id,content,content_sha256,owner_scope,owner_consented,metadata_enc "
                "FROM knowledge_items"
            ).fetchall()
        self.assertEqual(before, after)

    def test_integrity_audit_recovers_after_key_rotation_and_reopen(self):
        active_id = self.store.remember(
            "post rotation active fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        revoked_id = self.store.remember(
            "post rotation revoked fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        self.assertTrue(self.store.revoke_consent(revoked_id))
        new_key = bytes(reversed(range(32)))
        self.assertEqual(self.store.rotate_encryption_key(new_key), 2)
        reopened = KnowledgeStore(
            self.store.path, Journal(), encryption_key=new_key
        )
        self.assertEqual(reopened.verify_integrity(), 2)
        self.assertEqual([item["id"] for item in reopened.export()], [active_id])

    def test_integrity_audit_passes_after_retention_and_deletion(self):
        expired_id = self.store.remember(
            "expired recovery fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        deleted_id = self.store.remember(
            "deleted recovery fixture", category="test",
            provenance="synthetic", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                (time.time() - 1, expired_id),
            )
        self.assertEqual(self.store.prune_expired(), 1)
        self.assertTrue(self.store.delete(deleted_id))
        self.assertEqual(self.store.verify_integrity(), 0)
        with sqlite3.connect(self.store.path) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")



    def test_hkdf_uses_distinct_content_and_metadata_domains(self):
        from dw_engine.knowledge_crypto import KnowledgeCipherError
        cipher = self.store._cipher
        self.assertNotEqual(cipher._content_key, cipher._metadata_key)
        self.assertTrue(cipher.encrypt("domain-1", "content").startswith("dwenc:v2:"))
        content_ciphertext = cipher.encrypt("domain-1", "content")
        metadata_ciphertext = cipher.encrypt_metadata("domain-1", "metadata")
        self.assertEqual("content", cipher.decrypt("domain-1", content_ciphertext))
        self.assertEqual("metadata", cipher.decrypt_metadata("domain-1", metadata_ciphertext))
        with self.assertRaises(KnowledgeCipherError):
            cipher.decrypt("domain-1", metadata_ciphertext)
        with self.assertRaises(KnowledgeCipherError):
            cipher.decrypt_metadata("domain-1", content_ciphertext)

    def test_legacy_v1_content_and_metadata_migrate_to_v2(self):
        import json
        import os
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        self.store.remember(
            "legacy v1 compatibility fixture", category="private-category",
            tags=["legacy"], provenance="legacy-source", owner_consented=True,
        )
        item = self.store.export()[0]
        item_id = item["id"]
        aead = AESGCM(self.key)

        def legacy(value, aad):
            nonce = os.urandom(12)
            encrypted = aead.encrypt(nonce, value.encode("utf-8"), aad.encode("utf-8"))
            import base64
            return "dwenc:v1:" + base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")

        metadata = {
            "category": item["category"], "tags": item["tags"],
            "provenance": item["provenance"], "source_id": item["source_id"],
            "source_version": item["source_version"], "confidence": item["confidence"],
        }
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content=?,metadata_enc=? WHERE id=?",
                (
                    legacy(item["content"], "dw-knowledge:v1:" + item_id),
                    legacy(
                        json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                        "dw-knowledge:v1:" + item_id + ":metadata",
                    ),
                    item_id,
                ),
            )
        reopened = KnowledgeStore(self.store.path, Journal(), encryption_key=self.key)
        self.assertEqual("legacy v1 compatibility fixture", reopened.export()[0]["content"])
        with sqlite3.connect(self.store.path) as db:
            content, metadata_ciphertext = db.execute(
                "SELECT content,metadata_enc FROM knowledge_items WHERE id=?", (item_id,)
            ).fetchone()
        self.assertTrue(content.startswith("dwenc:v2:"))
        self.assertTrue(metadata_ciphertext.startswith("dwenc:v2:"))

    def test_backup_creation_is_encrypted_and_never_overwrites(self):
        from dw_engine.knowledge_backup import create_knowledge_backup
        marker = "DW-BACKUP-SYNTHETIC-MARKER-991"
        self.store.remember(marker, category="backup-test", provenance="synthetic", owner_consented=True)
        backup_path = self.root / "knowledge.backup"
        result = create_knowledge_backup(self.store.path, backup_path, self.key)
        blob = backup_path.read_bytes()
        self.assertTrue(blob.startswith(b"DWBK1\x00"))
        self.assertNotIn(marker.encode('utf-8'), blob)
        self.assertTrue(result["encrypted"])
        with self.assertRaises(FileExistsError):
            create_knowledge_backup(self.store.path, backup_path, self.key)

    def test_authenticated_backup_restore_round_trips_synthetic_database(self):
        from dw_engine.knowledge_backup import create_knowledge_backup, restore_knowledge_backup

        marker = "DW-RESTORE-SYNTHETIC-ROUNDTRIP-551"
        self.store.remember(
            marker, category="restore-test", provenance="synthetic fixture",
            owner_consented=True,
        )
        backup_path = self.root / "knowledge.backup"
        restored_path = self.root / "restored.sqlite3"
        create_knowledge_backup(self.store.path, backup_path, self.key)

        result = restore_knowledge_backup(backup_path, restored_path, self.key)
        self.assertEqual("ok", result["integrity"])
        self.assertFalse(result["overwritten"])
        self.assertEqual(0o600, restored_path.stat().st_mode & 0o777)
        restored = KnowledgeStore(restored_path, Journal(), encryption_key=self.key)
        self.assertEqual(marker, restored.search(marker)[0]["content"])

    def test_restore_rejects_wrong_key_without_creating_target(self):
        from dw_engine.knowledge_backup import (
            KnowledgeBackupError, create_knowledge_backup, restore_knowledge_backup,
        )

        self.store.remember(
            "wrong-key restore fixture", category="restore-test",
            provenance="synthetic", owner_consented=True,
        )
        backup_path = self.root / "wrong-key.backup"
        target = self.root / "wrong-key-restored.sqlite3"
        create_knowledge_backup(self.store.path, backup_path, self.key)
        with self.assertRaisesRegex(KnowledgeBackupError, "authentication failed"):
            restore_knowledge_backup(backup_path, target, bytes(reversed(self.key)))
        self.assertFalse(target.exists())

    def test_restore_rejects_tampered_backup_without_creating_target(self):
        from dw_engine.knowledge_backup import (
            KnowledgeBackupError, create_knowledge_backup, restore_knowledge_backup,
        )

        self.store.remember(
            "tamper restore fixture", category="restore-test",
            provenance="synthetic", owner_consented=True,
        )
        backup_path = self.root / "tampered.backup"
        target = self.root / "tampered-restored.sqlite3"
        create_knowledge_backup(self.store.path, backup_path, self.key)
        blob = bytearray(backup_path.read_bytes())
        blob[-1] ^= 0x01
        backup_path.write_bytes(blob)
        with self.assertRaisesRegex(KnowledgeBackupError, "authentication failed"):
            restore_knowledge_backup(backup_path, target, self.key)
        self.assertFalse(target.exists())

    def test_restore_refuses_existing_target_without_explicit_overwrite(self):
        from dw_engine.knowledge_backup import create_knowledge_backup, restore_knowledge_backup

        self.store.remember(
            "no overwrite restore fixture", category="restore-test",
            provenance="synthetic", owner_consented=True,
        )
        backup_path = self.root / "no-overwrite.backup"
        target = self.root / "existing-target.sqlite3"
        create_knowledge_backup(self.store.path, backup_path, self.key)
        target.write_bytes(b"preserve existing fixture")
        with self.assertRaises(FileExistsError):
            restore_knowledge_backup(backup_path, target, self.key)
        self.assertEqual(b"preserve existing fixture", target.read_bytes())

    def test_restore_overwrites_only_when_explicitly_requested(self):
        from dw_engine.knowledge_backup import create_knowledge_backup, restore_knowledge_backup

        marker = "DW-RESTORE-EXPLICIT-OVERWRITE-772"
        self.store.remember(
            marker, category="restore-test", provenance="synthetic",
            owner_consented=True,
        )
        backup_path = self.root / "explicit-overwrite.backup"
        target = self.root / "replace-fixture.sqlite3"
        create_knowledge_backup(self.store.path, backup_path, self.key)
        target.write_bytes(b"old synthetic target")
        result = restore_knowledge_backup(backup_path, target, self.key, overwrite=True)
        self.assertTrue(result["overwritten"])
        restored = KnowledgeStore(target, Journal(), encryption_key=self.key)
        self.assertEqual(marker, restored.search(marker)[0]["content"])

    def test_runtime_mek_resolution_accepts_synthetic_base64_environment_value(self):
        import base64
        from unittest.mock import patch
        from dw_engine.knowledge_key import load_configured_mek
        encoded = base64.urlsafe_b64encode(self.key).decode("ascii")
        with patch.dict("os.environ", {"DW_KNOWLEDGE_ENCRYPTION_KEY": encoded}):
            self.assertEqual(self.key, load_configured_mek())

    def test_local_mek_file_is_owner_only_and_never_overwritten(self):
        from dw_engine.knowledge_key import create_runtime_mek, load_runtime_mek
        key_path = self.root / "private" / "knowledge.mek"
        created = create_runtime_mek(key_path)
        self.assertEqual(key_path, created)
        self.assertEqual(0o600, key_path.stat().st_mode & 0o777)
        self.assertEqual(0o700, key_path.parent.stat().st_mode & 0o777)
        self.assertEqual(32, len(load_runtime_mek(key_path)))
        with self.assertRaises(FileExistsError):
            create_runtime_mek(key_path)

    def test_runtime_mek_rejects_symlinked_parent_component(self):
        from dw_engine.knowledge_key import create_runtime_mek, load_runtime_mek

        real_parent = self.root / "real-private"
        real_parent.mkdir(mode=0o700)
        symlink_parent = self.root / "linked-private"
        symlink_parent.symlink_to(real_parent, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "symlink"):
            create_runtime_mek(symlink_parent / "knowledge.mek")

        real_key = real_parent / "knowledge.mek"
        real_key.write_bytes(self.key)
        real_key.chmod(0o600)
        with self.assertRaisesRegex(ValueError, "symlink"):
            load_runtime_mek(symlink_parent / "knowledge.mek")

    def test_runtime_mek_rejects_symlinked_key_file(self):
        from dw_engine.knowledge_key import load_runtime_mek

        real_key = self.root / "real-knowledge.mek"
        real_key.write_bytes(self.key)
        real_key.chmod(0o600)
        linked_key = self.root / "linked-knowledge.mek"
        linked_key.symlink_to(real_key)
        with self.assertRaisesRegex(ValueError, "symlink"):
            load_runtime_mek(linked_key)


if __name__ == "__main__":
    unittest.main()
