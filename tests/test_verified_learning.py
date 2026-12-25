from pathlib import Path
import tempfile
import unittest

from dw_engine.memory import EngineeringMemory
from dw_engine.memory_outbox import MemorySyncOutbox
from dw_engine.memory_sync_contracts import create_event_envelope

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

    def test_downloaded_cloudflare_pattern_is_retrieved_for_future_tasks(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "journal.sqlite3")
            envelope = create_event_envelope(
                event_id="11111111-1111-4111-8111-111111111111",
                installation_id="dw-test-installation",
                local_sequence=1,
                event_type="verified_repair_pattern",
                payload={
                    "task_id": "task-0123456789abcdef",
                    "failure_fingerprint": "a" * 64,
                    "repair_fingerprint": "b" * 64,
                    "language": "cpp",
                    "topic": "algorithm",
                    "failure_class": "syntax",
                    "resolution_class": "bounded_repair_passed",
                    "verified_checks": 3,
                },
            )
            MemorySyncOutbox(memory).apply_download_batch(
                "dw-test-installation",
                [{"server_sequence": 1, "envelope": envelope}],
                expected_cursor=0,
                new_cursor=1,
            )
            context = memory.learning_context()
            self.assertIn("hosted_verified_repair_pattern", context)
            self.assertIn('"language": "cpp"', context)
            relevant = memory.search_verified_repair_patterns("Fix C++ syntax errors")
            self.assertIn('"language": "cpp"', relevant)
            self.assertIn('"relevance": 8', relevant)


if __name__ == "__main__":
    unittest.main()
