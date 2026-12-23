import tempfile
import unittest
from pathlib import Path

from dw_engine.task_ledger import TaskLedger, TaskLedgerError


class TaskLedgerTests(unittest.TestCase):
    def make_ledger(self, root, verifier=None):
        state = root / "state"
        state.mkdir(mode=0o700)
        return TaskLedger(state / "tasks.sqlite3", approval_verifier=verifier)

    def test_registration_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            first = ledger.register("task-1", "idem-1")
            second = ledger.register("task-1", "idem-1")
            self.assertEqual(first["task_id"], second["task_id"])
            self.assertEqual(0, second["attempts"])
            with self.assertRaises(TaskLedgerError):
                ledger.register("task-1", "different-key")
            with self.assertRaises(TaskLedgerError):
                ledger.register("task-other", "idem-1")

    def test_start_and_completion_are_idempotent_and_evidence_bound(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-2", "idem-2")
            started = ledger.start("task-2")
            self.assertEqual("running", started["status"])
            self.assertEqual(1, ledger.start("task-2")["attempts"])
            completed = ledger.complete("task-2", "sha256:artifact")
            self.assertEqual("completed", completed["status"])
            self.assertEqual("completed", ledger.complete("task-2", "ignored")["status"])

    def test_retry_budget_is_bounded(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-3", "idem-3", max_attempts=1)
            ledger.start("task-3")
            blocked = ledger.fail("task-3", "transient_io")
            self.assertEqual("blocked", blocked["status"])
            with self.assertRaises(TaskLedgerError):
                ledger.retry("task-3")

    def test_high_risk_and_unverified_approval_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp), verifier=lambda task, ref: False)
            ledger.register("task-4", "idem-4", risk="high")
            self.assertEqual("needs_input", ledger.start("task-4")["status"])
            ledger.register("task-5", "idem-5", approval_required=True)
            self.assertEqual("needs_input", ledger.start("task-5", approval_ref="owner-approval:abc")["status"])

    def test_verified_approval_can_resume_pending_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp), verifier=lambda task, ref: task == "task-6" and ref == "owner-approval:ok")
            ledger.register("task-6", "idem-6", approval_required=True)
            self.assertEqual("needs_input", ledger.start("task-6")["status"])
            started = ledger.start("task-6", approval_ref="owner-approval:ok")
            self.assertEqual("running", started["status"])
            self.assertEqual(1, started["attempts"])
            self.assertIsNotNone(started["approval_ref_hash"])

    def test_invalid_approval_cannot_resume_pending_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp), verifier=lambda task, ref: False)
            ledger.register("task-8", "idem-8", approval_required=True)
            self.assertEqual("needs_input", ledger.start("task-8")["status"])
            denied = ledger.start("task-8", approval_ref="owner-approval:bad")
            self.assertEqual("needs_input", denied["status"])
            self.assertEqual(0, denied["attempts"])
            self.assertIsNone(denied["approval_ref_hash"])

    def test_cancel_is_idempotent_for_pending_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-7", "idem-7")
            self.assertEqual("cancelled", ledger.cancel("task-7")["status"])
            self.assertEqual("cancelled", ledger.cancel("task-7")["status"])
