"""Focused tests for the DW Unified Brain control-plane foundation."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from dw_engine.autonomy import GateEvidence
from dw_engine.brain import (
    BrainStatus,
    CapabilityDescriptor,
    CapabilityRegistry,
    DecisionAction,
    Objective,
    UnifiedBrain,
)
from dw_engine.contracts import Task
from dw_engine.runtime import Runtime, RuntimeConfig


class UnifiedBrainTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / "target"
        self.root.mkdir()
        (self.root / "README.md").write_text("# fixture\n", encoding="utf-8")
        self.runtime = Runtime(RuntimeConfig(self.root, Path(self.temp.name) / "memory.sqlite3"))
        self.brain = UnifiedBrain(self.runtime)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_default_registry_describes_specialists_without_executing_them(self) -> None:
        names = {item["name"] for item in self.brain.capabilities}
        self.assertIn("repository_intelligence", names)
        self.assertIn("quality_assurance", names)
        self.assertIn("autonomy_governance", names)

    def test_registry_rejects_duplicate_capability(self) -> None:
        registry = CapabilityRegistry()
        item = CapabilityDescriptor("planner", "strategy", ("plan",))
        registry.register(item)
        with self.assertRaises(ValueError):
            registry.register(item)

    def test_objective_validates_identity_and_risk(self) -> None:
        objective = Objective("mission-1", "Build control plane", risk="normal")
        self.assertEqual(objective.id, "mission-1")
        with self.assertRaises(ValueError):
            Objective("bad id", "Invalid")
        with self.assertRaises(ValueError):
            Objective("mission-2", "Invalid risk", risk="extreme")

    def test_observe_collects_repository_and_memory_state(self) -> None:
        observation = self.brain.observe()
        self.assertEqual(self.brain.status, BrainStatus.READY)
        self.assertGreaterEqual(observation["inventory_files"], 1)
        self.assertIn("memory_events", observation)
        self.assertEqual(self.runtime.memory.verify(), observation["memory_events"] + 1)

    def test_plan_delegates_to_existing_dependency_planner(self) -> None:
        tasks = [
            Task("second", "Second", depends_on=("first",)),
            Task("first", "First"),
        ]
        planned = self.brain.plan(tasks)
        self.assertEqual([task.id for task in planned], ["first", "second"])
        self.assertEqual(self.brain.status, BrainStatus.READY)

    def test_recovery_decision_respects_bounded_runtime_policy(self) -> None:
        decision = self.brain.recover(
            failure_kind="assertion_failure", attempts=99, risk="normal",
            validation_failed=True,
        )
        self.assertEqual(decision.action, DecisionAction.BLOCK)
        self.assertEqual(self.brain.status, BrainStatus.BLOCKED)

    def test_transition_delegates_to_fail_closed_autonomy_gate(self) -> None:
        state = self.brain.transition(
            "queued", GateEvidence(task_authorized=True), risk="normal"
        )
        self.assertEqual(state, "planned")
        blocked = self.brain.transition("planned", GateEvidence(), risk="normal")
        self.assertEqual(blocked, "blocked")
        self.assertEqual(self.brain.status, BrainStatus.BLOCKED)


if __name__ == "__main__":
    unittest.main()
