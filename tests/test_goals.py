from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.goals import GoalCoordinator, GoalGraph, GoalStatus, GoalTask
from dw_engine.memory import EngineeringMemory


class GoalGraphTests(unittest.TestCase):
    def test_graph_order_is_deterministic_and_dependencies_are_enforced(self):
        graph = GoalGraph([
            GoalTask("publish", "Publish", "release", depends_on=("build",)),
            GoalTask("test", "Test", "validation", depends_on=("build",)),
            GoalTask("build", "Build", "coding"),
        ])
        self.assertEqual(graph.order, ("build", "publish", "test"))
        statuses = {task_id: GoalStatus.QUEUED for task_id in graph.order}
        self.assertEqual([task.id for task in graph.ready(statuses)], ["build"])

    def test_graph_rejects_duplicate_ids_missing_dependencies_and_cycles(self):
        with self.assertRaisesRegex(ValueError, "unique"):
            GoalGraph([GoalTask("same", "A", "test"), GoalTask("same", "B", "test")])
        with self.assertRaisesRegex(ValueError, "Unknown dependencies"):
            GoalGraph([GoalTask("a", "A", "test", depends_on=("missing",))])
        with self.assertRaisesRegex(ValueError, "cycle"):
            GoalGraph([
                GoalTask("a", "A", "test", depends_on=("b",)),
                GoalTask("b", "B", "test", depends_on=("a",)),
            ])


class GoalCoordinatorPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.memory = EngineeringMemory(Path(self.temp.name) / "memory.sqlite3")
        self.graph = GoalGraph([
            GoalTask("prepare", "Prepare", "build"),
            GoalTask("publish", "Publish", "release", depends_on=("prepare",)),
        ])

    def test_transitions_replay_after_restart_without_duplicate_journal_events(self):
        coordinator = GoalCoordinator(self.memory, self.graph)
        coordinator.transition("prepare", GoalStatus.PLANNED, reason="Plan accepted.")
        coordinator.transition("prepare", GoalStatus.RUNNING, reason="Work started.")
        coordinator.transition(
            "prepare", GoalStatus.COMPLETED,
            reason="Validation evidence recorded.", evidence_ref="ci://run/42",
        )
        event_count = self.memory.verify()

        restored = GoalCoordinator(self.memory, self.graph)

        self.assertEqual(restored.statuses["prepare"], GoalStatus.COMPLETED)
        self.assertEqual(restored.statuses["publish"], GoalStatus.QUEUED)
        self.assertEqual([item.current for item in restored.transitions], [
            GoalStatus.PLANNED, GoalStatus.RUNNING, GoalStatus.COMPLETED,
        ])
        self.assertEqual([item.id for item in self.graph.ready(restored.statuses)], ["publish"])
        self.assertEqual(self.memory.verify(), event_count)

    def test_dependency_and_owner_approval_are_checked_before_running(self):
        graph = GoalGraph([
            GoalTask("base", "Base", "build"),
            GoalTask("critical", "Critical", "release", depends_on=("base",),
                     risk="critical", owner_approval_required=True),
        ])
        coordinator = GoalCoordinator(self.memory, graph)
        coordinator.transition("critical", GoalStatus.PLANNED, reason="Plan.")
        with self.assertRaises(PermissionError):
            coordinator.transition("critical", GoalStatus.RUNNING, reason="Start before dependency.", owner_approved=True)
        coordinator.transition("base", GoalStatus.PLANNED, reason="Plan dependency.")
        coordinator.transition("base", GoalStatus.RUNNING, reason="Start dependency.")
        coordinator.transition("base", GoalStatus.COMPLETED, reason="Dependency validated.", evidence_ref="ci://base/1")
        with self.assertRaises(PermissionError):
            coordinator.transition("critical", GoalStatus.RUNNING, reason="Start without owner approval.")
        coordinator.transition("critical", GoalStatus.RUNNING, reason="Approved start.", owner_approved=True)
        self.assertEqual(coordinator.statuses["critical"], GoalStatus.RUNNING)

    def test_illegal_transitions_and_completion_without_evidence_are_rejected(self):
        coordinator = GoalCoordinator(self.memory, self.graph)
        with self.assertRaisesRegex(ValueError, "Illegal goal transition"):
            coordinator.transition("prepare", GoalStatus.COMPLETED, reason="Skip lifecycle.")
        coordinator.transition("prepare", GoalStatus.PLANNED, reason="Plan.")
        coordinator.transition("prepare", GoalStatus.RUNNING, reason="Start.")
        with self.assertRaisesRegex(ValueError, "evidence reference"):
            coordinator.transition("prepare", GoalStatus.COMPLETED, reason="No evidence.")

    def test_replay_rejects_duplicate_or_out_of_sequence_journal_records(self):
        payload = {
            "schema": 1, "task_id": "prepare", "from": "queued", "to": "planned",
            "reason": "Plan.", "evidence_ref": None, "risk": "normal",
            "owner_approved": False,
        }
        self.memory.append("goal_state_transition", payload)
        self.memory.append("goal_state_transition", payload)
        with self.assertRaisesRegex(ValueError, "out of sequence or duplicated"):
            GoalCoordinator(self.memory, self.graph)

    def test_replay_rejects_running_transition_without_recorded_owner_approval(self):
        graph = GoalGraph([
            GoalTask("critical", "Critical", "release", risk="critical", owner_approval_required=True),
        ])
        self.memory.append("goal_state_transition", {
            "schema": 1, "task_id": "critical", "from": "queued", "to": "planned",
            "reason": "Plan.", "evidence_ref": None, "risk": "critical",
            "owner_approved": False,
        })
        self.memory.append("goal_state_transition", {
            "schema": 1, "task_id": "critical", "from": "planned", "to": "running",
            "reason": "Start.", "evidence_ref": None, "risk": "critical",
            "owner_approved": False,
        })
        with self.assertRaisesRegex(ValueError, "lacks required owner approval"):
            GoalCoordinator(self.memory, graph)


if __name__ == "__main__":
    unittest.main()
