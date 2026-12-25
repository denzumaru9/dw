import unittest

from dw_engine.code_extraction import extract_code


class CodeExtractionTests(unittest.TestCase):
    def test_extracts_python_fence_with_surrounding_explanation(self):
        raw = "Here is the solution:\n```python\ndef count_words(text):\n    return len(text.split())\n```\nDone."
        self.assertEqual(extract_code(raw, "python"), "def count_words(text):\n    return len(text.split())")

    def test_extracts_unlabeled_single_fence(self):
        self.assertEqual(extract_code("```\nconst x = 1;\n```", "javascript"), "const x = 1;")

    def test_rejects_multiple_fences(self):
        with self.assertRaisesRegex(ValueError, "multiple code fences"):
            extract_code("```js\nlet x=1\n```\n```js\nlet y=2\n```", "javascript")

    def test_rejects_unmatched_fence_marker(self):
        with self.assertRaisesRegex(ValueError, "malformed fences"):
            extract_code("```python\\nprint(1)\\n```\\n```", "python")

    def test_rejects_mismatched_language(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            extract_code("```python\nprint(1)\n```", "cpp")

    def test_rejects_empty_fence(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            extract_code("```python\n\n```", "python")

    def test_preserves_unfenced_output_for_validator(self):
        raw = "const sumEven = values => values.filter(x => x % 2 === 0).reduce((a,b)=>a+b,0);"
        self.assertEqual(extract_code(raw, "javascript"), raw)

    def test_rejects_empty_response(self):
        with self.assertRaisesRegex(ValueError, "empty"):
            extract_code("  ", "python")


if __name__ == "__main__":
    unittest.main()
