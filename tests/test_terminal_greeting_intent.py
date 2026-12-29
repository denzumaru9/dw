from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from dw_engine.conversation import ConversationEngine
from dw_engine.terminal import TerminalMailbox, TerminalResponder


class _Runtime:
    def __init__(self):
        self.config = SimpleNamespace(repository=Path("/tmp/dw-fixture"))
        self.brain = SimpleNamespace(status=SimpleNamespace(value="ready"), invoke=self.invoke)
        self.calls = []

    def invoke(self, capability, operation, **kwargs):
        self.calls.append((capability, operation))
        if capability == "conversation":
            return SimpleNamespace(success=True, output="Siap, saya bantu.", reason="ok")
        raise AssertionError(f"Unexpected Brain call: {capability}.{operation}")


class TerminalGreetingIntentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.mailbox = TerminalMailbox(Path(self.temp.name) / "terminal.sqlite3")
        self.runtime = _Runtime()
        self.responder = TerminalResponder(self.mailbox, self.runtime)

    def test_standalone_greetings_receive_short_reply_without_brain_or_status(self):
        for greeting in (
            "halo", "Halo!", "hai", "HI.", "hello", "hey DW",
            "selamat pagi", "selamat siang", "selamat sore",
            "selamat malam", "assalamualaikum",
        ):
            with self.subTest(greeting=greeting):
                self.runtime.calls.clear()
                self.assertEqual(
                    self.responder.handle(greeting),
                    "Halo! Ada yang bisa saya bantu?",
                )
                self.assertEqual(self.runtime.calls, [])

    def test_greeting_prefix_does_not_hide_an_actual_request(self):
        answer = self.responder.handle("Halo, tolong buatkan ringkasan proyek.")
        self.assertEqual(answer, "Siap, saya bantu.")
        self.assertEqual(
            self.runtime.calls,
            [("conversation", "reply_to_message")],
        )

    def test_stream_handle_routes_plain_text_through_unified_brain(self):
        chunks = list(self.responder.stream_handle("Cari informasi tentang protokol HTTP."))
        self.assertEqual(chunks, ["Siap, saya bantu."])
        self.assertEqual(
            self.runtime.calls,
            [("conversation", "reply_to_message")],
        )

    def test_feedback_command_records_only_rating_and_reply_hash(self):
        import hashlib
        recorded = []
        self.runtime.memory = SimpleNamespace(append=lambda kind, payload: recorded.append((kind, payload)))
        self.mailbox.send_from_dw("reply:1", "Jawaban terakhir.")
        self.assertIn("Feedback dicatat", self.responder.handle("/feedback too_long"))
        self.assertEqual(recorded[0][0], "conversation_feedback")
        self.assertEqual(recorded[0][1]["rating"], "too_long")
        self.assertEqual(recorded[0][1]["response_sha256"], hashlib.sha256("Jawaban terakhir.".encode()).hexdigest())
        self.assertNotIn("text", recorded[0][1])

    def test_feedback_rejects_unknown_rating(self):
        self.assertIn("Format:", self.responder.handle("/feedback make_it_long"))

    def test_conversation_prompt_forbids_unsolicited_operational_reports(self):
        engine = ConversationEngine(infer=lambda *_args, **_kwargs: ("ok", "mock", "test"))
        _text, prompt = engine._build_prompt(self.mailbox, "apa kabar?", None)
        self.assertIn("jangan membuat laporan status", prompt)
        self.assertIn("kecuali owner memintanya secara eksplisit", prompt)
        self.assertIn("Jangan menafsirkan sapaan atau obrolan biasa", prompt)
        self.assertIn("pengujian aman", prompt)
        self.assertIn("payload eksploitasi", prompt)


if __name__ == "__main__":
    unittest.main()
