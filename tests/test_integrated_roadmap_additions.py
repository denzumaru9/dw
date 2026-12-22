"""Regression tests prepared for the final owner-authorized validation campaign.

These tests are authored during implementation but deliberately NOT RUN until
all roadmap phases are implemented, per PROJECT_RULES.md.
"""
import hashlib
import tempfile
import unittest
from pathlib import Path

from dw_engine.conversation import ConversationConfig, ConversationEngine
from dw_engine.knowledge import KnowledgeError, KnowledgeStore
from llm_provider import local_runtime_status
from dw_engine.media import (
    MediaInput,
    MediaKind,
    MediaProcessingStatus,
    process_local_media_bytes,
)
from dw_engine.terminal import TerminalMailbox


class JournalStub:
    def __init__(self, fail_kind=None):
        self.events = []
        self.fail_kind = fail_kind

    def append(self, kind, payload):
        if kind == self.fail_kind:
            raise OSError("journal unavailable")
        self.events.append((kind, payload))
        return len(self.events)


class KnowledgeRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.journal = JournalStub()
        self.store = KnowledgeStore(self.root / "knowledge.sqlite3", self.journal)

    def tearDown(self):
        self.temp.cleanup()

    def remember(self, content, category="project", tags=(), provenance="owner note"):
        return self.store.remember(
            content, category=category, tags=tags, provenance=provenance,
            owner_consented=True, retention_days=90,
        )

    def test_consent_is_required(self):
        with self.assertRaises(PermissionError):
            self.store.remember(
                "sensitive item", category="note", provenance="owner",
                owner_consented=False,
            )

    def test_relevance_matches_content_and_metadata_and_ranks(self):
        weaker = self.remember("general engineering memory")
        stronger = self.remember(
            "DW Terminal local memory integration", category="DW",
            tags=("terminal", "memory"), provenance="roadmap owner",
        )
        results = self.store.search_relevant("apa status DW terminal memory", limit=5)
        self.assertEqual(results[0]["id"], stronger)
        self.assertIn(weaker, {item["id"] for item in results})
        self.assertGreater(results[0]["relevance"], 0)

    def test_secret_like_content_is_rejected(self):
        with self.assertRaises(PermissionError):
            self.remember("api_key=private-secret-value")

    def test_journal_failure_rolls_back_new_item(self):
        self.journal.fail_kind = "knowledge_item_saved"
        with self.assertRaises(OSError):
            self.remember("must not remain active")
        self.assertEqual(self.store.export(), [])

    def test_delete_reports_completion_journal_failure_after_delete(self):
        item_id = self.remember("delete me")
        self.journal.fail_kind = "knowledge_item_deleted"
        with self.assertRaisesRegex(KnowledgeError, "was deleted from active storage"):
            self.store.delete(item_id)
        self.assertEqual(self.store.export(), [])


class MediaProcessorTests(unittest.TestCase):
    def descriptor(self, content, *, mime="text/markdown", kind=MediaKind.DOCUMENT, consent=True):
        return MediaInput(
            kind=kind, content_type=mime, size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(), owner_consented=consent,
        )

    def test_extracts_verified_utf8_markdown(self):
        content = b"# DW notes\nLocal-only text."
        result = process_local_media_bytes(self.descriptor(content), content)
        self.assertEqual(result.status, MediaProcessingStatus.EXTRACTED_TEXT)
        self.assertEqual(result.text, content.decode("utf-8"))

    def test_rejects_digest_mismatch(self):
        content = b"actual content"
        descriptor = self.descriptor(b"different bytes")
        result = process_local_media_bytes(descriptor, content)
        self.assertEqual(result.status, MediaProcessingStatus.DIGEST_MISMATCH)

    def test_pdf_requires_separate_processor(self):
        content = b"%PDF fake descriptor content"
        result = process_local_media_bytes(
            self.descriptor(content, mime="application/pdf"), content
        )
        self.assertEqual(result.status, MediaProcessingStatus.PROCESSOR_UNAVAILABLE)

    def test_requires_owner_consent(self):
        content = b"private text"
        result = process_local_media_bytes(self.descriptor(content, consent=False), content)
        self.assertEqual(result.status, MediaProcessingStatus.METADATA_REJECTED)


class ConversationContextTests(unittest.TestCase):
    class Mailbox:
        def list_history(self, after=0, limit=50):
            return [
                {"direction": "owner_to_dw", "status": "processed", "text": "prior user context"},
                {"direction": "dw_to_owner", "status": "delivered", "text": "prior DW answer"},
            ]

    def test_conversation_uses_retrieved_knowledge_as_context(self):
        captured = {}

        def infer(prompt, json_mode=False):
            captured["prompt"] = prompt
            return "answer", "local", "fixture-model"

        engine = ConversationEngine(infer=infer)
        answer = engine.reply(
            self.Mailbox(), "What is DW memory?",
            knowledge=[{
                "content": "Owner-approved DW memory note",
                "category": "project",
                "provenance": "owner",
            }],
        )
        self.assertEqual(answer, "answer")
        self.assertIn("Owner-approved DW memory note", captured["prompt"])
        self.assertIn("referensi tidak tepercaya", captured["prompt"])

    def test_context_budget_limits_history_with_long_knowledge(self):
        captured = {}

        def infer(prompt, json_mode=False):
            captured["prompt"] = prompt
            return "answer", "local", "fixture-model"

        config = ConversationConfig(max_history_messages=12, max_context_chars=1000, max_output_chars=4000)
        engine = ConversationEngine(config=config, infer=infer)
        engine.reply(
            self.Mailbox(), "current question",
            knowledge=[{"content": "k" * 3000, "category": "note", "provenance": "source"}],
        )
        self.assertLessEqual(len(captured["prompt"]), 8000)
        self.assertIn("current question", captured["prompt"])

    def test_invalid_context_limits_are_rejected(self):
        with self.assertRaises(ValueError):
            ConversationConfig(max_context_chars=-1)

    def test_local_runtime_status_never_discloses_endpoint_or_claims_health(self):
        status = local_runtime_status({
            "DW_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
            "DW_LOCAL_MODEL": "owner-local-model",
        })
        self.assertTrue(status["configured"])
        self.assertFalse(status["endpoint_disclosed"])
        self.assertFalse(status["external_fallback"])
        self.assertIn("health has not been probed", status["detail"])


class TerminalReplyRecoveryTests(unittest.TestCase):
    def test_existing_reply_is_found_by_original_message_id(self):
        with tempfile.TemporaryDirectory() as directory:
            mailbox = TerminalMailbox(Path(directory) / "terminal.sqlite3")
            owner = mailbox.send_from_owner("owner-message-1", "hello DW")
            mailbox.send_from_dw(f"reply:{owner['id']}", "already persisted")
            existing = mailbox.existing_reply(owner["id"])
            self.assertIsNotNone(existing)
            self.assertEqual(existing["text"], "already persisted")


if __name__ == "__main__":
    unittest.main()
