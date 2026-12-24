from pathlib import Path
import tempfile
import unittest

from dw_engine.memory import EngineeringMemory

class VerifiedLearningTests(unittest.TestCase):
    def test_only_repairs_that_pass_both_gates_enter_learning_context(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "journal.sqlite3")
            memory.append("pipeline_repair_result", {
                "task_id": "task-1", "attempt": 1, "failure_fingerprint": "a" * 64,
                "repair_fingerprint": "b" * 64, "validation_passed": False,
                "quality_passed": True, "failed_checks": ["pytest"],
                "repair_strategy": "bounded_model_repair",
            })
            memory.append("pipeline_repair_result", {
                "task_id": "task-2", "attempt": 1, "failure_fingerprint": "c" * 64,
                "repair_fingerprint": "d" * 64, "validation_passed": True,
                "quality_passed": True, "failed_checks": [],
                "repair_strategy": "bounded_model_repair",
            })
            context = memory.learning_context()
            self.assertIn("task-2", context)
            self.assertIn("failure_fingerprint", context)
            self.assertIn("repair_fingerprint", context)
            self.assertNotIn("task-1", context)

    def test_learning_context_verifies_journal_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "journal.sqlite3")
            memory.append("pipeline_repair_result", {
                "task_id": "task-3", "validation_passed": True, "quality_passed": True,
                "failure_fingerprint": "e" * 64, "repair_fingerprint": "f" * 64,
            })
            self.assertIn("task-3", memory.learning_context())

if __name__ == "__main__":
    unittest.main()
