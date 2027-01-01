import unittest

from dw_engine.response_quality import deduplicate_repeated_lines, deduplicate_stream


class ResponseQualityTests(unittest.TestCase):

    def test_extracts_explicit_multi_part_requirements(self):
        from dw_engine.response_quality import extract_answer_requirements
        self.assertEqual(
            extract_answer_requirements("Jelaskan identitas, tujuan, arsitektur, dan kemampuan DW."),
            ["identitas", "tujuan", "arsitektur", "kemampuan DW"],
        )
        self.assertEqual(
            extract_answer_requirements("Rincian:\n1. Tujuan\n2. Batasan\n3. Status"),
            ["Tujuan", "Batasan", "Status"],
        )

    def test_completeness_checker_reports_missing_requested_parts(self):
        from dw_engine.response_quality import verify_answer_completeness
        result = verify_answer_completeness(
            "Jelaskan identitas, tujuan, arsitektur, dan kemampuan DW.",
            "Identitas DW adalah Deterministic Worker. Tujuannya membantu orkestrasi tugas.",
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["missing"], ["arsitektur", "kemampuan DW"])

    def test_completeness_checker_rejects_weak_partial_keyword_overlap(self):
        from dw_engine.response_quality import verify_answer_completeness
        result = verify_answer_completeness(
            "Jelaskan identitas, tujuan, dan kemampuan model lokal.",
            "Identitas dan tujuan sudah dijelaskan. Kemampuan model belum dijelaskan.",
        )
        self.assertEqual(result["status"], "incomplete")
        self.assertEqual(result["missing"], ["kemampuan model lokal"])
        ability = next(item for item in result["coverage"] if item["requirement"] == "kemampuan model lokal")
        self.assertEqual(ability["matched_tokens"], ["kemampuan", "model"])
        self.assertAlmostEqual(ability["token_coverage"], 2 / 3, places=3)
        self.assertFalse(ability["covered"])

    def test_completeness_coverage_exposes_matched_evidence_tokens(self):
        from dw_engine.response_quality import verify_answer_completeness
        result = verify_answer_completeness(
            "Jelaskan identitas, tujuan, arsitektur DW.",
            "Identitas DW adalah Deterministic Worker. Tujuan DW adalah orkestrasi. Arsitektur DW memakai modul terpisah.",
        )
        self.assertEqual(result["status"], "complete")
        self.assertTrue(all(item["covered"] for item in result["coverage"]))
        self.assertTrue(all(item["matched_tokens"] for item in result["coverage"]))

    def test_completeness_checker_does_not_apply_to_single_part_chat(self):
        from dw_engine.response_quality import verify_answer_completeness
        self.assertEqual(
            verify_answer_completeness("Apa itu DW?", "DW adalah Deterministic Worker.")["status"],
            "not_applicable",
        )

    def test_removes_repeated_numbered_sections_without_changing_first_copy(self):
        text = (
            "1. Kemampuan utama\n"
            "DW dapat menjelaskan tugas secara terbatas dan berbasis konteks.\n"
            "\n"
            "2. Kemampuan utama\n"
            "DW dapat menjelaskan tugas secara terbatas dan berbasis konteks.\n"
        )
        result = deduplicate_repeated_lines(text)
        self.assertEqual(result.count("DW dapat menjelaskan"), 1)
        self.assertEqual(result.count("Kemampuan utama"), 1)

    def test_preserves_repeated_lines_inside_code_fences(self):
        code = "1. Example\n\n```python\nreturn value\nreturn value\n```\n"
        result = deduplicate_repeated_lines(code)
        self.assertEqual(result.count("return value"), 2)

    def test_stream_preserves_repeated_code_lines_inside_fences(self):
        chunks = ["```python\nreturn value\n", "return value\n```\n"]
        self.assertEqual("".join(deduplicate_stream(chunks)), "".join(chunks))

    def test_keeps_distinct_lines_and_short_repeated_terms(self):
        text = "Status: siap\nStatus: siap\nDW dapat membaca konteks lokal.\nDW memvalidasi keluaran."
        self.assertEqual(
            deduplicate_repeated_lines(text),
            "Status: siap\nStatus: siap\nDW dapat membaca konteks lokal.\nDW memvalidasi keluaran.",
        )

    def test_stream_filter_handles_chunk_boundaries(self):
        chunks = ["1. Ringkasan\nDW menjawab sesuai konteks ", "dan batasan.\n",
                  "2. Ringkasan\nDW menjawab sesuai konteks dan batasan.\n"]
        self.assertEqual(
            "".join(deduplicate_stream(chunks)),
            "1. Ringkasan\nDW menjawab sesuai konteks dan batasan.\n",
        )


if __name__ == "__main__":
    unittest.main()
