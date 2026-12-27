"""Reproducible bounded evidence for argv-only validation runs."""
import sys
import tempfile
import unittest
from pathlib import Path

from dw_engine.validation import ValidationCommand, ValidationError, run_validation


class ValidationEvidenceTests(unittest.TestCase):
    def test_success_records_command_digest_duration_and_counts(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run_validation(
                Path(directory),
                [ValidationCommand("small-check", (sys.executable, "-c", "print('ok')"))],
            )
        self.assertTrue(report["passed"])
        self.assertEqual((report["total"], report["passed_count"], report["failed_count"]), (1, 1, 0))
        row = report["checks"][0]
        self.assertEqual(row["stdout"].strip(), "ok")
        self.assertEqual(len(row["command_sha256"]), 64)
        self.assertGreaterEqual(row["duration_ms"], 0)
        self.assertFalse(row["timed_out"])

    def test_large_output_is_bounded_and_explicitly_marked(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run_validation(
                Path(directory),
                [ValidationCommand("large-output", (sys.executable, "-c", "print('x' * 14000)"))],
            )
        row = report["checks"][0]
        self.assertTrue(row["passed"])
        self.assertEqual(len(row["stdout"]), 12000)
        self.assertTrue(row["stdout_truncated"])

    def test_timeout_is_reported_as_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            report = run_validation(
                Path(directory),
                [ValidationCommand("timeout", (sys.executable, "-c", "import time; time.sleep(2)"), timeout_seconds=1)],
            )
        self.assertFalse(report["passed"])
        self.assertTrue(report["checks"][0]["timed_out"])

    def test_rejects_non_command_and_boolean_timeout(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValidationError):
                run_validation(Path(directory), ["python -c pass"])
            with self.assertRaises(ValidationError):
                run_validation(Path(directory), [ValidationCommand("bad", (sys.executable,), timeout_seconds=True)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
