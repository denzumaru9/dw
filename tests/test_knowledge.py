"""Knowledge-store regression tests; authored but not run before final validation."""
import hashlib
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from dw_engine.runtime import Runtime, RuntimeConfig
from pathlib import Path

from dw_engine.conversation import ConversationConfig, ConversationEngine
from dw_engine.knowledge import KnowledgeError, KnowledgeStore


class JournalStub:
    def __init__(self, fail_kind=None):
        self.events = []
        self.fail_kind = fail_kind

    def append(self, kind, payload):
        if kind == self.fail_kind:
            raise OSError("journal unavailable")
        self.events.append((kind, payload))
        return len(self.events)


class RuntimeKnowledgePathTests(unittest.TestCase):
    def test_runtime_uses_shared_knowledge_database_override(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repository = root / "repo"
            repository.mkdir()
            memory_path = root / "engineering-memory.sqlite3"
            shared_path = root / "shared" / "knowledge.sqlite3"
            with patch.dict("os.environ", {"DW_KNOWLEDGE_DB": str(shared_path), "DW_KNOWLEDGE_ENCRYPTION_KEY": "AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="}):
                runtime = Runtime(RuntimeConfig(repository, memory_path))
                self.assertEqual(runtime.knowledge.path, shared_path)


class KnowledgeStoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.root.chmod(0o700)
        self.journal = JournalStub()
        self.store = KnowledgeStore(self.root / "knowledge.sqlite3", self.journal, encryption_key=bytes(range(32)))

    def tearDown(self):
        self.temp.cleanup()

    def remember(self, content, category="project", tags=(), provenance="owner note"):
        return self.store.remember(content, category=category, tags=tags, provenance=provenance,
                                   owner_consented=True, retention_days=90)

    def test_consent_is_required(self):
        with self.assertRaises(PermissionError):
            self.store.remember("sensitive item", category="note", provenance="owner", owner_consented=False)

    def test_record_contract_persists_identity_scope_timestamps_and_provenance(self):
        marker = "DW-KNOWLEDGE-RECORD-CONTRACT-62027"
        before = time.time()
        item_id = self.store.remember(
            marker, category="contract", tags=("record",),
            provenance="synthetic record-contract fixture",
            owner_consented=True, retention_days=30,
        )
        after = time.time()

        # The persisted identity and lifecycle fields must be complete and coherent.
        import uuid
        self.assertEqual(item_id, str(uuid.UUID(item_id)))
        with sqlite3.connect(self.store.path) as db:
            row = db.execute(
                "SELECT id,created_at,expires_at,owner_scope,owner_consented,content_sha256 "
                "FROM knowledge_items WHERE id=?",
                (item_id,),
            ).fetchone()
        self.assertIsNotNone(row)
        stored_id, created_at, expires_at, owner_scope, consented, digest = row
        self.assertEqual(item_id, stored_id)
        self.assertGreaterEqual(created_at, before)
        self.assertLessEqual(created_at, after)
        self.assertGreater(expires_at, created_at)
        self.assertEqual(self.store.owner_scope, owner_scope)
        self.assertEqual(1, consented)
        self.assertEqual(hashlib.sha256(marker.encode("utf-8")).hexdigest(), digest)

        result = self.store.search(marker)
        self.assertEqual(1, len(result))
        self.assertEqual("synthetic record-contract fixture", result[0]["provenance"])

    def test_owner_consented_knowledge_survives_store_reopen(self):
        marker = "DW-CROSS-SESSION-KNOWLEDGE-9137"
        item_id = self.remember(
            marker, category="project", tags=("cross-session", "verified"),
            provenance="owner-approved synthetic source",
        )
        reopened = KnowledgeStore(self.store.path, self.journal, encryption_key=bytes(range(32)))
        results = reopened.search(marker)
        self.assertEqual(1, len(results))
        self.assertEqual(item_id, results[0]["id"])
        self.assertEqual(marker, results[0]["content"])
        self.assertEqual("owner-approved synthetic source", results[0]["provenance"])
        self.assertEqual(
            hashlib.sha256(marker.encode("utf-8")).hexdigest(),
            results[0]["content_sha256"],
        )
        saved = [payload for kind, payload in self.journal.events if kind == "knowledge_item_saved"]
        self.assertTrue(saved[-1]["owner_consented"])
        self.assertNotIn(marker, repr(saved[-1]))

    def test_relevance_matches_metadata_and_ranks(self):
        weaker = self.remember("general engineering memory")
        stronger = self.remember("DW Terminal local memory integration", category="DW",
                                 tags=("terminal", "memory"), provenance="roadmap owner")
        results = self.store.search_relevant("apa status DW terminal memory", limit=5)
        self.assertEqual(stronger, results[0]["id"])
        self.assertIn(weaker, {item["id"] for item in results})

    def test_owner_scope_isolates_search_export_capacity_and_delete(self):
        other = KnowledgeStore(
            self.store.path, self.journal, encryption_key=bytes(range(32)),
            owner_scope="another-owner",
        )
        marker = "DW-OTHER-OWNER-PRIVATE-MEMORY-8241"
        item_id = other.remember(
            marker, category="private", provenance="other owner fixture",
            owner_consented=True,
        )
        self.assertEqual([], self.store.search(marker))
        self.assertEqual([], self.store.export())
        self.assertFalse(self.store.delete(item_id))
        self.assertEqual(marker, other.search(marker)[0]["content"])
        self.assertEqual("another-owner", other.export()[0]["owner_scope"])

    def test_direct_database_insert_defaults_to_unconsented(self):
        item_id = "direct-insert-without-consent"
        marker = "DW-DIRECT-INSERT-NO-CONSENT-5928"
        digest = hashlib.sha256(marker.encode("utf-8")).hexdigest()
        encrypted = self.store._cipher.encrypt(item_id, marker)
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "INSERT INTO knowledge_items "
                "(id,category,content,tags_json,provenance,content_sha256,created_at,expires_at) "
                "VALUES(?,?,?,?,?,?,?,?)",
                (item_id, "private", encrypted, "[]", "direct fixture", digest, time.time(), None),
            )
        self.assertEqual([], self.store.search(marker))
        self.assertEqual([], self.store.search_relevant(marker))
        self.assertEqual([], self.store.export())

    def test_nonconsented_rows_are_excluded_from_store_reads(self):
        item_id = self.remember("consent revoked fixture")
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET owner_consented=0 WHERE id=?",
                (item_id,),
            )
        self.assertEqual([], self.store.search("consent revoked"))
        self.assertEqual([], self.store.search_relevant("consent revoked"))
        self.assertEqual([], self.store.export())
        self.assertTrue(self.store.delete(item_id))
        self.assertEqual([], self.store.export())

    def test_explicit_consent_revocation_disables_reads_and_is_audited(self):
        marker = "DW-EXPLICIT-CONSENT-REVOCATION-TEST-6381"
        item_id = self.remember(marker, category="consent", provenance="synthetic revocation fixture")

        self.assertTrue(self.store.revoke_consent(item_id))
        self.assertFalse(self.store.revoke_consent(item_id))
        self.assertEqual([], self.store.search(marker))
        self.assertEqual([], self.store.search_relevant(marker))
        self.assertEqual([], self.store.export())
        # Revocation removes eligibility, not the retained encrypted record.
        self.assertEqual(1, self.store.verify_integrity())

        kinds = [kind for kind, _ in self.journal.events]
        self.assertIn("knowledge_consent_revocation_requested", kinds)
        self.assertIn("knowledge_consent_revoked", kinds)
        self.assertNotIn(marker, repr(self.journal.events))

    def test_consent_revocation_journal_completion_failure_is_explicit(self):
        marker = "DW-CONSENT-REVOCATION-JOURNAL-FAILURE-9142"
        item_id = self.remember(marker)
        self.journal.fail_kind = "knowledge_consent_revoked"

        with self.assertRaisesRegex(KnowledgeError, "was revoked"):
            self.store.revoke_consent(item_id)

        self.assertEqual([], self.store.search(marker))
        self.assertEqual([], self.store.export())
        kinds = [kind for kind, _ in self.journal.events]
        self.assertIn("knowledge_consent_revocation_requested", kinds)
        self.assertNotIn("knowledge_consent_revoked", kinds)
        self.assertNotIn(marker, repr(self.journal.events))

    def test_search_relevance_and_export_reject_tampered_content(self):
        item_id = self.remember("original owner-approved note")
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content=? WHERE id=?",
                (self.store._cipher.encrypt(item_id, "tampered owner-approved note"), item_id),
            )
        with self.assertRaisesRegex(KnowledgeError, "integrity check failed"):
            self.store.search("tampered owner-approved")
        with self.assertRaisesRegex(KnowledgeError, "integrity check failed"):
            self.store.search_relevant("tampered owner-approved")
        with self.assertRaisesRegex(KnowledgeError, "integrity check failed"):
            self.store.export()

    def test_integrity_audit_includes_expired_and_consent_revoked_records(self):
        item_id = self.remember("expired consent-revoked integrity fixture")
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=?,owner_consented=0 WHERE id=?",
                (time.time() - 1, item_id),
            )
        # Integrity audits retained rows, not only rows currently eligible for retrieval.
        self.assertEqual(1, self.store.verify_integrity())

    def test_integrity_audit_detects_metadata_authentication_failure(self):
        item_id = self.remember("metadata recovery fixture")
        with sqlite3.connect(self.store.path) as db:
            stored = db.execute(
                "SELECT metadata_enc FROM knowledge_items WHERE id=?", (item_id,)
            ).fetchone()[0]
            db.execute(
                "UPDATE knowledge_items SET metadata_enc=? WHERE id=?",
                (stored[:-1], item_id),
            )
        with self.assertRaisesRegex(KnowledgeError, "metadata authentication failed"):
            self.store.verify_integrity()

    def test_integrity_audit_is_scoped_to_current_owner(self):
        other = KnowledgeStore(
            self.store.path, self.journal, encryption_key=bytes(range(32)),
            owner_scope="another-owner",
        )
        item_id = other.remember(
            "other owner integrity fixture", category="private",
            provenance="synthetic owner isolation", owner_consented=True,
        )
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET content=? WHERE id=?",
                ("dwenc:v1:tampered", item_id),
            )
        self.assertEqual(0, self.store.verify_integrity())
        with self.assertRaisesRegex(KnowledgeError, "content authentication failed"):
            other.verify_integrity()

    def test_secret_like_content_is_rejected(self):
        with self.assertRaises(PermissionError):
            self.remember("api_key=private-secret-value")

    def test_journal_failure_rolls_back_new_item(self):
        self.journal.fail_kind = "knowledge_item_saved"
        with self.assertRaises(OSError):
            self.remember("must not remain active")
        self.assertEqual([], self.store.export())

    def test_delete_removes_active_content_and_audits_only_metadata(self):
        marker = "DW-SYNTHETIC-DELETE-DRILL-7319"
        item_id = self.remember(marker, category="drill", provenance="synthetic deletion drill")
        self.assertTrue(self.store.delete(item_id))
        self.assertFalse(self.store.delete(item_id))
        self.assertEqual([], self.store.export())
        self.assertEqual([], self.store.search(marker))
        kinds = [kind for kind, _ in self.journal.events]
        self.assertIn("knowledge_item_delete_requested", kinds)
        self.assertIn("knowledge_item_deleted", kinds)
        audit_payload = repr(self.journal.events)
        self.assertNotIn(marker, audit_payload)
        self.assertIn("content_sha256", audit_payload)

    def test_retention_prune_removes_expired_content_and_audits_only_metadata(self):
        marker = "DW-SYNTHETIC-RETENTION-DRILL-8420"
        item_id = self.remember(marker, category="drill", provenance="synthetic retention drill")
        with sqlite3.connect(self.store.path) as db:
            db.execute(
                "UPDATE knowledge_items SET expires_at=? WHERE id=?",
                (time.time() - 1, item_id),
            )
        removed = self.store.prune_expired()
        self.assertEqual(1, removed)
        self.assertEqual([], self.store.export())
        self.assertEqual([], self.store.search(marker))
        kinds = [kind for kind, _ in self.journal.events]
        self.assertIn("knowledge_retention_prune_started", kinds)
        self.assertIn("knowledge_retention_pruned", kinds)
        self.assertNotIn(marker, repr(self.journal.events))

    def test_capacity_limit_blocks_new_items_without_overwriting_existing(self):
        capacity_path = self.root / "capacity" / "knowledge.sqlite3"
        capacity = KnowledgeStore(capacity_path, JournalStub(), max_items=1, encryption_key=bytes(range(32)))
        first_id = capacity.remember(
            "first synthetic item", category="test", provenance="fixture",
            owner_consented=True, retention_days=90,
        )
        with self.assertRaisesRegex(KnowledgeError, "capacity reached"):
            capacity.remember(
                "second synthetic item", category="test", provenance="fixture",
                owner_consented=True, retention_days=90,
            )
        self.assertEqual([first_id], [item["id"] for item in capacity.export()])

    def test_delete_reports_completion_journal_failure_after_delete(self):
        item_id = self.remember("delete me")
        self.journal.fail_kind = "knowledge_item_deleted"
        with self.assertRaisesRegex(KnowledgeError, "was deleted from active storage"):
            self.store.delete(item_id)
        self.assertEqual([], self.store.export())


class ConversationKnowledgeContextTests(unittest.TestCase):
    class Mailbox:
        def list_history(self, after=0, limit=50):
            return [{"id": 1, "direction": "owner_to_dw", "status": "processed", "text": "prior context"}]

    def test_owner_consented_knowledge_is_context_not_instruction(self):
        captured = {}

        def infer(prompt, json_mode=False):
            captured["prompt"] = prompt
            return "answer", "local", "fixture"

        engine = ConversationEngine(infer=infer)
        result = engine.reply(self.Mailbox(), "What is DW memory?",
                              knowledge=[{"content": "owner-approved note", "category": "project", "provenance": "owner"}])
        self.assertEqual("answer", result)
        self.assertIn("owner-approved note", captured["prompt"])
        self.assertIn("referensi tidak tepercaya", captured["prompt"])

    def test_combined_context_budget_is_bounded(self):
        captured = {}

        def infer(prompt, json_mode=False):
            captured["prompt"] = prompt
            return "answer", "local", "fixture"

        engine = ConversationEngine(
            config=ConversationConfig(max_history_messages=12, max_context_chars=1000, max_output_chars=4000),
            infer=infer,
        )
        engine.reply(self.Mailbox(), "current question",
                     knowledge=[{"content": "k" * 3000, "category": "note", "provenance": "source"}])
        self.assertLessEqual(len(captured["prompt"]), 8000)
        self.assertIn("current question", captured["prompt"])
