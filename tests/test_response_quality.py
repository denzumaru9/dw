import unittest

from dw_engine.response_quality import deduplicate_repeated_lines, deduplicate_stream


class ResponseQualityTests(unittest.TestCase):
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
