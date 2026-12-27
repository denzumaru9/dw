"""Aggregate task-ledger observability without exposing task contents."""
import tempfile
import unittest
from pathlib import Path

from dw_engine.task_ledger import TaskLedger


class TaskLedgerSummaryTests(unittest.TestCase):
    def test_summary_counts_lifecycle_states_without_payloads(self):
        with tempfile.TemporaryDirectory() as directory:
            ledger = TaskLedger(Path(directory) / "ledger.sqlite3")
            ledger.register("queued", "key-queued")
            ledger.register("running", "key-running")
            ledger.start("running")
            ledger.register("done", "key-done")
            ledger.start("done")
            ledger.complete("done", "sha256:evidence")

            summary = ledger.status_summary()
            self.assertEqual(summary["total"], 3)
            self.assertEqual(summary["by_status"]["queued"], 1)
            self.assertEqual(summary["by_status"]["running"], 1)
            self.assertEqual(summary["by_status"]["completed"], 1)
            self.assertEqual(summary["active"], 2)
            self.assertEqual(summary["terminal"], 1)
            self.assertNotIn("tasks", summary)
            self.assertNotIn("evidence_ref", summary)

    def test_empty_summary_has_stable_zero_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            summary = TaskLedger(Path(directory) / "ledger.sqlite3").status_summary()
        self.assertEqual(summary["total"], 0)
        self.assertTrue(all(value == 0 for value in summary["by_status"].values()))


if __name__ == "__main__":
    unittest.main(verbosity=2)
