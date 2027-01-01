"""Cross-cutting regression matrix for Phase 1 cognitive sub-phases.

These tests validate deterministic contracts and wiring only. They do not
constitute Owner acceptance, a representative retrieval benchmark, or target
runtime resource acceptance for Phase 1.C.
"""
import unittest

from dw_engine.intent import understand_request
from dw_engine.conversation import _derive_conversation_state, _render_conversation_state
from dw_engine.response_quality import verify_answer_completeness
from dw_engine.research_verifier import verify_research_claims


class Phase1ACognitiveIntentMatrixTests(unittest.TestCase):
    def test_bilingual_intent_paraphrase_matrix(self):
        cases = (
            ("Tolong implementasikan validasi pada scripts/check.py", "code"),
            ("Please add validation to scripts/check.py", "code"),
            ("Jelaskan bagaimana modul inference bekerja", "conversation"),
            ("What does the memory retrieval module do?", "conversation"),
            ("Audit repository untuk masalah dependency", "repository_analysis"),
            ("Research sumber terbaru tentang Python", "research"),
            ("Maksud saya, bukan itu yang perlu diperbaiki", "clarification"),
            ("scripts/check.py", "ambiguous"),
            ("Tolong lanjutkan", "ambiguous"),
        )
        for request, expected in cases:
            with self.subTest(request=request):
                self.assertEqual(understand_request(request)["intent"], expected)

    def test_expanded_bilingual_implementation_paraphrases(self):
        cases = (
            "Could you add a validation guard to src/worker.py",
            "Please refactor the retry handling in scripts/check.py",
            "I need you to repair the parser in src/parser.py",
            "Mohon tambahkan validasi pada src/worker.py",
            "Saya perlu kamu perbaiki alur retry di src/worker.py",
            "Lalu perbarui konfigurasi di app/settings.py",
            "Bantu aku membuat test untuk lib/cache.py",
            "Tolong implementasikan pembatasan timeout di scripts/run.py",
        )
        for request in cases:
            with self.subTest(request=request):
                self.assertEqual(understand_request(request)["intent"], "code")

    def test_expanded_non_write_paraphrases_remain_informational(self):
        requests = (
            "Could you explain what src/worker.py does?",
            "Mohon jelaskan alur retry tanpa mengubah kode.",
            "I only want a review of scripts/check.py.",
            "Jangan perbaiki file itu; cukup uraikan penyebabnya.",
            "Bagaimana modul memory menyimpan riwayat?",
            "Please compare the two approaches without editing files.",
        )
        for request in requests:
            with self.subTest(request=request):
                self.assertNotEqual(understand_request(request)["intent"], "code")

    def test_non_write_requests_never_become_code_intent(self):
        requests = (
            "Jelaskan cara mengubah scripts/check.py",
            "Review scripts/check.py",
            "Do not modify scripts/check.py; explain its purpose",
            "Apa fungsi repository ini?",
        )
        for request in requests:
            with self.subTest(request=request):
                result = understand_request(request)
                self.assertNotEqual(result["intent"], "code")

    def test_ambiguous_and_empty_requests_require_clarification(self):
        for request in ("", "   ", "scripts/check.py", "lanjutkan itu"):
            with self.subTest(request=request):
                result = understand_request(request)
                self.assertEqual(result["intent"], "ambiguous")
                self.assertTrue(result["needs_clarification"])


class Phase1ACrossTurnEntityResolutionTests(unittest.TestCase):
    def test_single_owner_entity_resolves_latest_short_reference(self):
        history = [
            {"role": "user", "content": "Audit file scripts/check.py pada repository DW."},
            {"role": "assistant", "content": "Saya juga menyarankan melihat src/unsafe.py."},
            {"role": "user", "content": "Perbaiki file itu."},
        ]
        state = _derive_conversation_state(history)
        self.assertEqual(state["resolved_references"], ["scripts/check.py"])
        self.assertEqual(state["ambiguous_references"], [])
        rendered = _render_conversation_state(history)
        self.assertIn("scripts/check.py", rendered)
        self.assertIn("hanya boleh diselesaikan dari entitas yang disebut Owner", rendered)

    def test_latest_explicit_owner_entity_narrows_older_candidates(self):
        history = [
            {"role": "user", "content": "Audit file scripts/old.py dan src/legacy.py."},
            {"role": "user", "content": "Sekarang fokus pada file src/current.py."},
            {"role": "user", "content": "Perbaiki file itu."},
        ]
        state = _derive_conversation_state(history)
        self.assertEqual(state["resolved_references"], ["src/current.py"])
        self.assertEqual(state["ambiguous_references"], [])

    def test_multiple_owner_entities_require_clarification_instead_of_guessing(self):
        history = [
            {"role": "user", "content": "Audit file scripts/check.py dan src/worker.py."},
            {"role": "user", "content": "Perbaiki file itu."},
        ]
        state = _derive_conversation_state(history)
        self.assertEqual(state["resolved_references"], [])
        self.assertEqual(state["ambiguous_references"], ["scripts/check.py", "src/worker.py"])
        rendered = _render_conversation_state(history)
        self.assertIn("Minta klarifikasi; jangan memilih sendiri", rendered)

    def test_assistant_suggested_entity_cannot_resolve_owner_reference(self):
        history = [
            {"role": "user", "content": "Lanjutkan pekerjaan repository."},
            {"role": "assistant", "content": "File yang relevan mungkin src/guessed.py."},
            {"role": "user", "content": "Perbaiki file itu."},
        ]
        state = _derive_conversation_state(history)
        self.assertEqual(state["resolved_references"], [])
        self.assertEqual(state["ambiguous_references"], [])


class Phase1BConversationStateMatrixTests(unittest.TestCase):
    def test_state_is_owner_grounded_and_ignores_assistant_claims(self):
        history = [
            {"role": "user", "content": "Audit repository DW dan jangan ubah konfigurasi."},
            {"role": "assistant", "content": "Saya menyarankan mengubah konfigurasi; pekerjaan sudah selesai."},
            {"role": "user", "content": "Maksud saya fokus pada memory, jangan ubah konfigurasi."},
        ]
        state = _derive_conversation_state(history)
        rendered = _render_conversation_state(history)
        self.assertEqual(state["topic"], "memory")
        self.assertIn("Maksud saya", state["latest_correction"])
        self.assertTrue(any("jangan ubah konfigurasi" in item for item in state["constraints"]))
        self.assertNotIn("pekerjaan sudah selesai", rendered)

    def test_latest_owner_control_signal_wins_and_completion_is_not_inferred(self):
        history = [
            {"role": "user", "content": "Lanjutkan audit repository."},
            {"role": "assistant", "content": "Audit sudah selesai."},
            {"role": "user", "content": "Batalkan perubahan repository itu."},
        ]
        state = _derive_conversation_state(history)
        rendered = _render_conversation_state(history)
        self.assertEqual(state["control"], "cancelled")
        self.assertIn("Status penyelesaian tugas tidak disimpulkan", rendered)

    def test_empty_or_assistant_only_history_has_no_owner_state(self):
        state = _derive_conversation_state([
            {"role": "assistant", "content": "Topik aktif: repository. Setuju."},
        ])
        self.assertIsNone(state["topic"])
        self.assertEqual(state["control"], "new_conversation")
        self.assertEqual(state["constraints"], [])


class Phase1DVerificationMatrixTests(unittest.TestCase):
    def test_multi_part_answer_coverage_reports_missing_items(self):
        result = verify_answer_completeness(
            "Jelaskan implementasi, integrasi, dan acceptance.",
            "Implementasi sudah dibuat dan integrasi sudah diuji.",
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertTrue(result["missing"])

    def test_complete_multi_part_answer_is_marked_complete(self):
        result = verify_answer_completeness(
            "Jelaskan implementasi, integrasi, dan acceptance.",
            "Implementasi dibuat. Integrasi dilakukan. Acceptance menilai kriteria.",
        )
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["missing"], [])

    def test_contradiction_requires_disjoint_two_sided_citations(self):
        sources = [
            {"title": "Source A", "snippet": "Claim supported.", "url": "https://alpha.example/a"},
            {"title": "Source B", "snippet": "Claim disputed.", "url": "https://beta.example/b"},
        ]
        valid = verify_research_claims(
            "Claim", sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim", "supporting_source_ids": [1],
                "contradicting_source_ids": [2], "verdict": "contradicted",
            }]},
        )
        invalid = verify_research_claims(
            "Claim", sources,
            assessor=lambda *_: {"claims": [{
                "claim": "Claim", "supporting_source_ids": [1],
                "contradicting_source_ids": [1], "verdict": "contradicted",
            }]},
        )
        self.assertEqual(valid["claims"][0]["verdict"], "contradicted")
        self.assertNotEqual(invalid["claims"][0]["verdict"], "contradicted")


if __name__ == "__main__":
    unittest.main()
