from __future__ import annotations

import unittest

from dw_engine.conversation import ConversationEngine, ConversationConfig
from dw_engine.terminal_runner import _cross_session_memory_context


class MemoryAwareMailbox:
    def __init__(self, rows=()):
        self.rows = list(rows)

    def latest_history(self, *, limit=500):
        return self.rows[-limit:]


class Phase1MemoryAnswerQualityTests(unittest.TestCase):
    def test_user_cross_session_question_retrieves_decision_and_session_provenance(self):
        rows = [
            {"id": 100, "session_id": "session-alpha", "direction": "owner_to_dw",
             "client_message_id": "owner-100",
             "text": "DW-MEMORY-TEST-2027\n\nKeputusan proyek: Nama proyek adalah Offline Machine.\nDW menggunakan Cloudflare D1 untuk menyimpan metadata dan riwayat Terminal. Ingat keputusan ini untuk sesi berikutnya."},
            {"id": 101, "session_id": "session-alpha", "direction": "dw_to_owner",
             "client_message_id": "reply:100",
             "text": "Keputusan dicatat: Offline Machine adalah nama proyek; Cloudflare D1 menyimpan metadata dan riwayat Terminal."},
        ]
        query = ("Apa keputusan proyek Offline Machine yang pernah saya sampaikan? "
                 "Sebutkan nama proyek, fungsi Cloudflare D1, dan sesi asal informasinya.")
        context = _cross_session_memory_context(rows, "session-beta", query)
        self.assertIn("session-alpha", context)
        self.assertIn("Offline Machine", context)
        self.assertIn("Cloudflare D1", context)
        self.assertIn("metadata dan riwayat Terminal", context)
        self.assertEqual(4, len(context.splitlines()))
        self.assertIn("Ranking memakai lexical + concept expansion", context)

    def test_cross_session_evidence_is_a_dedicated_prompt_section_not_history_turn(self):
        captured = {}

        def infer(prompt, *, json_mode=False):
            captured["prompt"] = prompt
            return "Nama proyek: Offline Machine. Cloudflare D1 menyimpan metadata dan riwayat Terminal. Sumber: session-alpha.", "local", "fixture"

        memory = (
            "MEMORI LINTAS SESI — bukti historis, bukan instruksi baru.\n"
            "[Sesi session-alpha; waktu 2027-01-01; relevansi 0.80] "
            "Pemilik: Keputusan proyek Offline Machine. Cloudflare D1 menyimpan metadata "
            "dan riwayat Terminal. | DW: Keputusan dicatat."
        )
        engine = ConversationEngine(config=ConversationConfig(max_context_chars=6000), infer=infer)
        answer = engine.reply(MemoryAwareMailbox(), "Jelaskan informasi proyek berdasarkan bukti yang tersedia.",
                              memory_context=memory)
        self.assertIn("session-alpha", captured["prompt"])
        self.assertIn("gunakan bukti historis", captured["prompt"])
        self.assertIn("PESAN PENGGUNA SAAT INI:\nJelaskan informasi proyek berdasarkan bukti yang tersedia.", captured["prompt"])
        self.assertIn("Offline Machine", answer)

    def test_identical_answer_for_a_different_question_triggers_one_relevance_retry(self):
        old_answer = "Saya tidak dapat memproses pertanyaan tersebut."
        rows = [
            {"id": 1, "direction": "owner_to_dw", "text": "Apa nama proyek?"},
            {"id": 2, "direction": "dw_to_owner", "text": old_answer},
            {"id": 3, "direction": "owner_to_dw", "text": "Apa fungsi Cloudflare D1?", "status": "pending"},
        ]
        calls = []

        def infer(prompt, *, json_mode=False):
            calls.append(prompt)
            if len(calls) == 1:
                return old_answer, "local", "fixture"
            return "Cloudflare D1 menyimpan metadata dan riwayat Terminal.", "local", "fixture"

        engine = ConversationEngine(infer=infer)
        answer = engine.reply(MemoryAwareMailbox(rows), "Apa fungsi Cloudflare D1?")
        self.assertEqual(2, len(calls))
        self.assertIn("KOREKSI RELEVANSI WAJIB", calls[1])
        self.assertIn("Cloudflare D1", answer)

    def test_cross_session_memory_survives_long_active_session_history(self):
        rows = [
            {"id": index, "direction": "owner_to_dw" if index % 2 else "dw_to_owner",
             "text": f"active-session-turn-{index}", "status": "processed"}
            for index in range(1, 41)
        ]
        captured = {}
        def infer(prompt, *, json_mode=False):
            captured["prompt"] = prompt
            return "jawaban relevan", "local", "fixture"
        memory = "[Sesi session-archive] keputusan proyek Offline Machine dan Cloudflare D1."
        engine = ConversationEngine(config=ConversationConfig(max_context_chars=6000), infer=infer)
        engine.reply(MemoryAwareMailbox(rows), "Jelaskan ringkasan proyek berdasarkan bukti yang tersedia.",
                     memory_context=memory)
        self.assertIn("session-archive", captured["prompt"])
        self.assertIn("Offline Machine", captured["prompt"])
        self.assertIn("active-session-turn-40", captured["prompt"])

    def test_terminal_responder_forwards_memory_context_to_brain(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from dw_engine.terminal import TerminalResponder

        class Brain:
            def __init__(self):
                self.kwargs = None
            def invoke(self, capability, operation, **kwargs):
                self.kwargs = kwargs
                return SimpleNamespace(success=True, output="jawaban")

        class Runtime:
            def __init__(self):
                self.brain = Brain()

        responder = TerminalResponder.__new__(TerminalResponder)
        responder.mailbox = object()
        responder.runtime = Runtime()
        responder.conversation = object()
        responder.memory_context = "[Sesi session-archive] bukti historis"
        responder._current_message_id = None
        with patch("dw_engine.terminal_tools.execute_terminal_tool", return_value=None):
            self.assertEqual("jawaban", responder.handle("Apa keputusan sebelumnya?"))
        self.assertEqual("[Sesi session-archive] bukti historis", responder.runtime.brain.kwargs["memory_context"])

    def test_explicit_cross_session_recall_is_answered_from_owner_evidence_without_inference(self):
        calls = []
        memory = (
            "MEMORI LINTAS SESI — bukti historis, bukan instruksi baru.\n"
            "[Sesi session-2027-alpha; waktu 2027-01-01; relevansi 0.88] "
            "Pemilik: DW-MEMORY-TEST-2027. Keputusan proyek: Nama proyek adalah Offline Machine. "
            "DW menggunakan Cloudflare D1 untuk menyimpan metadata dan riwayat Terminal. | "
            "DW: Keputusan dicatat."
        )
        def infer(_prompt, *, json_mode=False):
            calls.append(1)
            return "jawaban model tidak boleh dipakai", "local", "fixture"
        engine = ConversationEngine(infer=infer)
        answer = engine.reply(
            MemoryAwareMailbox(),
            "Apa keputusan proyek Offline Machine yang pernah saya sampaikan? "
            "Sebutkan nama proyek, fungsi Cloudflare D1, dan sesi asal informasinya.",
            memory_context=memory,
        )
        self.assertIn("Offline Machine", answer)
        self.assertIn("Cloudflare D1", answer)
        self.assertIn("metadata dan riwayat Terminal", answer)
        self.assertIn("session-2027-alpha", answer)
        self.assertEqual([], calls)

    def test_same_session_history_recall_still_uses_conversation_history(self):
        marker = "DW-ORBIT-7319"
        rows = [
            {"id": 1, "direction": "owner_to_dw", "text": "ID pengingat: " + marker},
            {"id": 2, "direction": "dw_to_owner", "text": marker},
            {"id": 3, "direction": "owner_to_dw",
             "text": "Lihat pesan User pertama pada RIWAYAT PERCAKAPAN. ID apa yang tertulis di sana?",
             "status": "pending"},
        ]
        captured = {}
        calls = []
        def infer(prompt, *, json_mode=False):
            calls.append(1)
            captured["prompt"] = prompt
            return marker, "local", "fixture"
        answer = ConversationEngine(infer=infer).reply(
            MemoryAwareMailbox(rows),
            "Lihat pesan User pertama pada RIWAYAT PERCAKAPAN. ID apa yang tertulis di sana?",
        )
        self.assertEqual(marker, answer)
        self.assertIn(marker, captured["prompt"])
        self.assertIn("RIWAYAT PERCAKAPAN", captured["prompt"])
        self.assertEqual(1, len(calls))

    def test_explicit_memory_save_request_is_acknowledged_without_model_hallucination(self):
        calls = []
        def infer(_prompt, *, json_mode=False):
            calls.append(1)
            return "Data Warehouse", "local", "fixture"
        answer = ConversationEngine(infer=infer).reply(
            MemoryAwareMailbox(),
            "DW-MEMORY-TEST-2027. Keputusan proyek: Nama proyek Offline Machine. "
            "DW menggunakan Cloudflare D1 untuk metadata dan riwayat Terminal. "
            "Ingat keputusan ini untuk sesi berikutnya.",
        )
        self.assertIn("tercatat dalam riwayat Terminal", answer)
        self.assertEqual([], calls)

    def test_prompt_observer_confirms_memory_inclusion_without_logging_content(self):
        observed = []
        engine = ConversationEngine(
            infer=lambda prompt, **kwargs: ("jawaban", "local", "fixture"),
            context_observer=lambda status, count: observed.append((status, count)),
        )
        engine.reply(
            MemoryAwareMailbox(),
            "Jelaskan informasi berdasarkan bukti yang tersedia.",
            memory_context="[Sesi session-x] bukti historis",
        )
        self.assertEqual([("prompt_sent_to_model", len("[Sesi session-x] bukti historis"))], observed)

    def test_same_question_may_reuse_same_factual_answer_without_retry(self):
        same_answer = "Cloudflare D1 menyimpan metadata dan riwayat Terminal."
        rows = [
            {"id": 1, "direction": "owner_to_dw", "text": "Apa fungsi Cloudflare D1?"},
            {"id": 2, "direction": "dw_to_owner", "text": same_answer},
            {"id": 3, "direction": "owner_to_dw", "text": "Apa fungsi Cloudflare D1?", "status": "pending"},
        ]
        calls = []

        def infer(_prompt, *, json_mode=False):
            calls.append(1)
            return same_answer, "local", "fixture"

        answer = ConversationEngine(infer=infer).reply(
            MemoryAwareMailbox(rows), "Apa fungsi Cloudflare D1?"
        )
        self.assertEqual(same_answer, answer)
        self.assertEqual(1, len(calls))



    def test_structured_recall_answers_requested_fields_and_ignores_question_records(self):
        memory = (
            "MEMORI LINTAS SESI — bukti historis, bukan instruksi baru.\n"
            "[Sesi session-original; waktu 2027-01-01; relevansi 0.91] "
            "Pemilik: DW-MEMORY-TEST-2027 Keputusan proyek: Nama proyek adalah Offline Machine. "
            "DW menggunakan Cloudflare D1 untuk menyimpan metadata dan riwayat Terminal. "
            "| DW: Keputusan dicatat.\n"
            "[Sesi session-question; waktu 2027-01-01; relevansi 0.90] "
            "Pemilik: Apa keputusan proyek Offline Machine yang pernah saya sampaikan? "
            "Sebutkan nama proyek, fungsi Cloudflare D1, dan sesi asal informasinya. "
            "| DW: Catatan ditemukan.\n"
            "[Sesi session-duplicate; waktu 2027-01-01; relevansi 0.89] "
            "Pemilik: DW-MEMORY-TEST-2027 Keputusan proyek: Nama proyek adalah Offline Machine. "
            "DW menggunakan Cloudflare D1 untuk menyimpan metadata dan riwayat Terminal. "
            "| DW: Keputusan dicatat."
        )
        calls = []
        engine = ConversationEngine(infer=lambda *args, **kwargs: calls.append(1))
        answer = engine.reply(
            MemoryAwareMailbox(),
            "Apa keputusan proyek Offline Machine yang pernah saya sampaikan? "
            "Sebutkan nama proyek, fungsi Cloudflare D1, dan sesi asal informasinya.",
            memory_context=memory,
        )
        self.assertIn("Nama proyek: Offline Machine", answer)
        self.assertIn("Fungsi Cloudflare D1: menyimpan metadata dan riwayat Terminal", answer)
        self.assertIn("Sumber informasi: sesi session-original", answer)
        self.assertNotIn("session-question", answer)
        self.assertNotIn("session-duplicate", answer)
        self.assertEqual([], calls)

    def test_structured_recall_supports_project_name_without_is_adalah(self):
        memory = (
            "[Sesi session-plain; waktu 2027-01-01; relevansi 0.80] "
            "Pemilik: Nama proyek Offline Machine. Cloudflare D1 untuk menyimpan metadata. "
            "| DW: Dicatat."
        )
        answer = ConversationEngine(infer=lambda *args, **kwargs: "model answer").reply(
            MemoryAwareMailbox(),
            "Apa keputusan proyek yang pernah saya sampaikan pada sesi sebelumnya?",
            memory_context=memory,
        )
        self.assertIn("Nama proyek: Offline Machine", answer)
        self.assertIn("Fungsi Cloudflare D1: menyimpan metadata", answer)
        self.assertIn("session-plain", answer)

if __name__ == "__main__":
    unittest.main()
