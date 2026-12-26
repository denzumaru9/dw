import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from dw_engine.task_ledger import TaskLedger, TaskLedgerError


class TaskLedgerTests(unittest.TestCase):
    def make_ledger(self, root, verifier=None):
        state = root / "state"
        state.mkdir(mode=0o700)
        return TaskLedger(state / "tasks.sqlite3", approval_verifier=verifier)

    def test_snapshot_restores_across_fresh_job_and_fails_closed_for_running_task(self):
        with tempfile.TemporaryDirectory() as first_dir, tempfile.TemporaryDirectory() as second_dir:
            first = self.make_ledger(Path(first_dir))
            first.register("task-running", "idem-running", max_attempts=2)
            first.start("task-running")
            first.register("task-complete", "idem-complete")
            first.start("task-complete")
            first.complete("task-complete", "sha256:proof")
            second = self.make_ledger(Path(second_dir))
            restored = second.restore_snapshot(first.export_snapshot())
            self.assertEqual({"restored": 2, "interrupted": 1}, restored)
            self.assertEqual("failed", second.get("task-running")["status"])
            self.assertEqual("worker_interrupted", second.get("task-running")["last_error_kind"])
            self.assertEqual(1, second.get("task-running")["attempts"])
            self.assertEqual("completed", second.get("task-complete")["status"])
            self.assertEqual("sha256:proof", second.get("task-complete")["evidence_ref"])
            self.assertEqual("queued", second.retry("task-running")["status"])

    def test_snapshot_restore_requires_fresh_ledger_and_valid_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-existing", "idem-existing")
            with self.assertRaises(TaskLedgerError):
                ledger.restore_snapshot({"schema_version": 1, "tasks": []})
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            with self.assertRaises(TaskLedgerError):
                ledger.restore_snapshot({"schema_version": 1, "tasks": [{"task_id": "bad"}]})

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
            self.assertEqual("completed", ledger.complete("task-2", "sha256:artifact")["status"])

    def test_transient_failures_retry_only_within_attempt_budget(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-transient", "idem-transient", max_attempts=2)
            first = ledger.start("task-transient")
            self.assertEqual(1, first["attempts"])
            failed = ledger.fail("task-transient", "transient_io")
            self.assertEqual("failed", failed["status"])
            self.assertEqual("queued", ledger.retry("task-transient")["status"])
            second = ledger.start("task-transient")
            self.assertEqual(2, second["attempts"])
            blocked = ledger.fail("task-transient", "timeout")
            self.assertEqual("blocked", blocked["status"])
            with self.assertRaisesRegex(TaskLedgerError, "not explicitly retryable"):
                ledger.retry("task-transient")

    def test_permanent_and_unknown_failures_block_without_retry(self):
        for error_kind in ("validation_error", "unknown_failure"):
            with self.subTest(error_kind=error_kind), tempfile.TemporaryDirectory() as tmp:
                ledger = self.make_ledger(Path(tmp))
                task_id = "task-" + error_kind
                ledger.register(task_id, "idem-" + error_kind, max_attempts=3)
                ledger.start(task_id)
                blocked = ledger.fail(task_id, error_kind)
                self.assertEqual("blocked", blocked["status"])
                self.assertEqual(error_kind, blocked["last_error_kind"])
                with self.assertRaisesRegex(TaskLedgerError, "not explicitly retryable"):
                    ledger.retry(task_id)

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

    def test_stale_running_tasks_are_recovered_without_automatic_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-stale", "idem-stale", max_attempts=2)
            ledger.start("task-stale")
            future = datetime.now(timezone.utc) + timedelta(hours=1)
            recovered = ledger.recover_stale_running(stale_after_seconds=60, now=future)
            self.assertEqual(1, len(recovered))
            self.assertEqual("failed", recovered[0]["status"])
            self.assertEqual("worker_interrupted", recovered[0]["last_error_kind"])
            self.assertEqual(1, recovered[0]["attempts"])
            self.assertEqual([], ledger.recover_stale_running(stale_after_seconds=60, now=future))
            self.assertEqual("queued", ledger.retry("task-stale")["status"])

    def test_stale_running_task_at_retry_limit_becomes_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-stale-limit", "idem-stale-limit", max_attempts=1)
            ledger.start("task-stale-limit")
            future = datetime.now(timezone.utc) + timedelta(hours=1)
            recovered = ledger.recover_stale_running(stale_after_seconds=60, now=future)
            self.assertEqual("blocked", recovered[0]["status"])
            with self.assertRaises(TaskLedgerError):
                ledger.retry("task-stale-limit")

    def test_heartbeat_only_refreshes_running_tasks(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-heartbeat", "idem-heartbeat")
            with self.assertRaises(TaskLedgerError):
                ledger.heartbeat("task-heartbeat")
            ledger.start("task-heartbeat")
            self.assertEqual("running", ledger.heartbeat("task-heartbeat")["status"])

    def test_completed_evidence_cannot_be_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-evidence", "idem-evidence")
            ledger.start("task-evidence")
            ledger.complete("task-evidence", "sha256:first")
            with self.assertRaises(TaskLedgerError):
                ledger.complete("task-evidence", "sha256:replacement")

    def test_cancel_is_idempotent_for_pending_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = self.make_ledger(Path(tmp))
            ledger.register("task-7", "idem-7")
            self.assertEqual("cancelled", ledger.cancel("task-7")["status"])
            self.assertEqual("cancelled", ledger.cancel("task-7")["status"])
