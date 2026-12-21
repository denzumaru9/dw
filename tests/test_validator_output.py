"""Regression tests for bounded, actionable validator diagnostics."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from local_coding_engine import _bounded_validator_output


class ValidatorOutputTests(unittest.TestCase):
    def test_preserves_failure_summary_and_traceback_tail(self):
        output = _bounded_validator_output(
            "header\n" + ("x" * 30000) + "\nFAIL: test_expected_behavior",
            "Traceback (most recent call last):\nAssertionError: expected 2, got 1",
            limit=2000,
        )
        self.assertLessEqual(len(output), 2100)
        self.assertIn("header", output)
        self.assertIn("FAIL: test_expected_behavior", output)
        self.assertIn("AssertionError: expected 2, got 1", output)
        self.assertIn("validator output truncated", output)

    def test_keeps_complete_short_output(self):
        output = _bounded_validator_output("2 tests ran", "OK")
        self.assertEqual(output, "2 tests ran\nOK")

    def test_handles_empty_streams(self):
        self.assertEqual(_bounded_validator_output("", ""), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
