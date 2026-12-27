"""Strict contracts and deterministic ordering for DW's task planner."""
import unittest

from dw_engine.contracts import Task
from dw_engine.planning import PlanningError, plan_tasks


class PlanningContractTests(unittest.TestCase):
    def test_completed_external_prerequisite_is_supported_without_mutation(self):
        completed = {"external-bootstrap"}
        tasks = [
            Task("b", "Second", depends_on=("a",)),
            Task("a", "First", depends_on=("external-bootstrap",)),
        ]
        self.assertEqual([item.id for item in plan_tasks(tasks, completed)],
                         ["a", "b"])
        self.assertEqual(completed, {"external-bootstrap"})

    def test_rejects_non_task_entries(self):
        with self.assertRaises(PlanningError):
            plan_tasks([{"id": "fake"}])

    def test_rejects_invalid_completed_argument(self):
        with self.assertRaises(PlanningError):
            plan_tasks([], completed=["done"])

    def test_rejects_malformed_completed_identifiers(self):
        with self.assertRaises(PlanningError):
            plan_tasks([], completed={"bad id"})

    def test_rejects_malformed_dependency_identifiers(self):
        task = Task("work", "Work", depends_on=("valid",))
        object.__setattr__(task, "depends_on", ("bad dependency",))
        with self.assertRaises(PlanningError):
            plan_tasks([task])

    def test_unknown_dependency_is_not_silently_satisfied(self):
        with self.assertRaises(PlanningError):
            plan_tasks([Task("work", "Work", depends_on=("missing",))])


if __name__ == "__main__":
    unittest.main(verbosity=2)
