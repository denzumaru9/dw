from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.brain.governance import AuthorityPolicy
from dw_engine.brain.state import GlobalStateReconciler, create_checkpoint, restore_checkpoint
from dw_engine.memory import EngineeringMemory
from dw_engine.runtime import Runtime, RuntimeConfig
from dw_engine.brain import Objective, UnifiedBrain


class BrainHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.memory = EngineeringMemory(Path(self.temp.name) / "memory.sqlite3")

    def test_unknown_operations_are_denied_by_default(self):
        policy = AuthorityPolicy("owner/dw")
        self.assertFalse(policy.authorize("invented_operation")[0])
        self.assertFalse(policy.authorize("shell_exec")[0])
        self.assertFalse(policy.authorize("delete_database")[0])
        self.assertTrue(policy.authorize("verify_history")[0])
        self.assertTrue(policy.authorize("sum")[0])

    def test_events_page_covers_more_than_one_thousand_records(self):
        for index in range(1005):
            self.memory.append("filler", {"index": index})
        first = self.memory.events_page(after_seq=0, limit=1000)
        second = self.memory.events_page(after_seq=first[-1]["seq"], limit=1000)
        self.assertEqual(len(first), 1000)
        self.assertEqual(len(second), 5)
        self.assertEqual(second[0]["payload"]["index"], 1000)
        self.assertEqual(len(self.memory.events_before(limit=1000)), 1000)

    def test_reconciler_sees_old_task_events_and_latest_terminal_state(self):
        self.memory.append("task_started", {"task_id": "historic"})
        for index in range(1005):
            self.memory.append("noise", {"index": index})
        self.memory.append("task_accepted", {"task_id": "historic"})
        state = GlobalStateReconciler().reconcile(self.memory)
        self.assertIn("historic", state.accepted_tasks)
        self.assertNotIn("historic", state.unresolved_tasks)
        self.assertEqual(state.memory_events, 1007)
        self.assertEqual(state.latest_event_kind, "task_accepted")

    def test_checkpoint_restore_scans_beyond_recent_window(self):
        expected = {"status": "ready", "objectives": [{"id": "historic"}]}
        create_checkpoint(self.memory, expected)
        for index in range(1005):
            self.memory.append("noise", {"index": index})
        self.assertEqual(restore_checkpoint(self.memory), expected)

    def test_checkpoint_rejects_active_objective_with_unaccepted_dependency(self):
        from dw_engine.brain.objectives import ObjectiveEngine

        engine = ObjectiveEngine()
        invalid_snapshot = [
            {
                "id": "dependency", "title": "Dependency", "description": "",
                "acceptance": [], "depends_on": [], "risk": "normal",
                "task_ids": [], "state": "pending", "evidence": [],
            },
            {
                "id": "child", "title": "Child", "description": "",
                "acceptance": [], "depends_on": ["dependency"], "risk": "normal",
                "task_ids": [], "state": "active", "evidence": [],
            },
        ]
        with self.assertRaisesRegex(ValueError, "Active objective checkpoint has unaccepted dependencies"):
            engine.restore_snapshot(invalid_snapshot)
        self.assertEqual(engine.snapshot(), ())

    def test_brain_restores_local_checkpoint_during_initialization(self):
        root = Path(self.temp.name) / "target"
        root.mkdir()
        (root / "README.md").write_text("# fixture\\n", encoding="utf-8")
        runtime = Runtime(RuntimeConfig(root, Path(self.temp.name) / "brain.sqlite3"))
        first = UnifiedBrain(runtime)
        first.add_objectives([Objective("persisted", "Persisted objective")])
        first.activate_objective("persisted")
        first.checkpoint()
        checkpoint_count_before = sum(
            event["kind"] == "unified_brain_checkpoint"
            for event in runtime.memory.events_page(after_seq=0, limit=1000)
        )

        restarted = UnifiedBrain(runtime)
        checkpoint_count_after = sum(
            event["kind"] == "unified_brain_checkpoint"
            for event in runtime.memory.events_page(after_seq=0, limit=1000)
        )
        self.assertEqual(checkpoint_count_after, checkpoint_count_before)
        snapshot = restarted.objectives.snapshot()
        self.assertEqual(snapshot[0]["id"], "persisted")
        self.assertEqual(snapshot[0]["state"], "active")

    def test_learning_context_finds_repair_evidence_older_than_recent_window(self):
        self.memory.append("quality_gate", {"task_id": "old-repair", "quality_passed": True})
        for index in range(1005):
            self.memory.append("noise", {"index": index})
        context = self.memory.learning_context(limit=1)
        self.assertIn("old-repair", context)


if __name__ == "__main__":
    unittest.main()
