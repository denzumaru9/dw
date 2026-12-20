import json
import tempfile
import unittest
from pathlib import Path

from engineering_memory import EngineeringMemory, mark_latest, unblock_task


class EngineeringMemoryTests(unittest.TestCase):
    def test_round_trip_preserves_dw_phase_acceptance(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{"status": "merged", "task": "task"}],
                              accepted_phases=[0, 1, 2, 3]).write(path)
            loaded = EngineeringMemory.read(path)
            self.assertEqual([0, 1, 2, 3], loaded.accepted_phases)

    def test_phase_review_merge_marks_phase_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{
                "status": "patch_generated",
                "task": "[DW_TASK_ID=phase-03-acceptance-review] [DW_PHASE_ACCEPTANCE=03] audit",
            }]).write(path)
            self.assertTrue(mark_latest(path, "merged", "independent review and required checks passed"))
            loaded = EngineeringMemory.read(path)
            self.assertIn(3, loaded.accepted_phases)

    def test_normal_task_merge_does_not_accept_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{"status": "patch_generated", "task": "[DW_TASK_ID=phase-03-task-01]"}]).write(path)
            mark_latest(path, "merged")
            self.assertEqual([], EngineeringMemory.read(path).accepted_phases)

    def test_blocked_task_persists_and_requires_explicit_unblock(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{
                "status": "patch_generated",
                "task": "[DW_TASK_ID=phase-03-task-01] failed",
            }]).write(path)
            mark_latest(path, "blocked", "bounded retries exhausted")
            loaded = EngineeringMemory.read(path)
            self.assertEqual(["phase-03-task-01"], loaded.blocked_task_ids)
            self.assertTrue(unblock_task(path, "phase-03-task-01"))
            self.assertEqual([], EngineeringMemory.read(path).blocked_task_ids)
            self.assertEqual("unblocked", EngineeringMemory.read(path).records[-1]["status"])

    def test_unblock_recovers_legacy_record_without_blocked_task_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            path.write_text(json.dumps({
                "records": [{
                    "status": "blocked",
                    "task": "[DW_TASK_ID=phase-03-task-02] OAuth patch generation exhausted",
                }],
            }), encoding="utf-8")
            self.assertTrue(unblock_task(path, "phase-03-task-02"))
            loaded = EngineeringMemory.read(path)
            self.assertEqual("unblocked", loaded.records[-1]["status"])
            self.assertEqual([], loaded.blocked_task_ids)

    def test_unblock_unknown_task_is_a_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory().write(path)
            self.assertFalse(unblock_task(path, "phase-03-task-99"))

    def test_failure_finalizer_does_not_reclassify_already_merged_task(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{
                "status": "merged",
                "task": "[DW_TASK_ID=phase-03-task-01] completed",
            }]).write(path)
            self.assertFalse(mark_latest(path, "blocked", "runtime provisioning failed before next task selection"))
            loaded = EngineeringMemory.read(path)
            self.assertEqual("merged", loaded.records[-1]["status"])
            self.assertEqual([], loaded.blocked_task_ids)

    def test_merge_finalizer_does_not_promote_unblocked_history_without_new_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "memory.json"
            EngineeringMemory(records=[{
                "status": "unblocked",
                "task": "[DW_TASK_ID=phase-03-task-01] requeued",
            }]).write(path)
            self.assertFalse(mark_latest(path, "merged", "no new execution record"))
            self.assertEqual("unblocked", EngineeringMemory.read(path).records[-1]["status"])


if __name__ == "__main__":
    unittest.main()
