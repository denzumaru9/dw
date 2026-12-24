from pathlib import Path
import tempfile
import unittest

from dw_engine.memory import EngineeringMemory
from dw_engine.memory_outbox import MemorySyncOutbox
from dw_engine.verified_learning_sync import enqueue_verified_repair_pattern

class VerifiedLearningSyncTests(unittest.TestCase):
    def test_successful_repair_queues_only_opaque_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "journal.sqlite3")
            queued = enqueue_verified_repair_pattern(
                memory,
                installation_id="dw-test-installation",
                task_id="phase-03-task-02",
                failure_fingerprint="a" * 64,
                repair_fingerprint="b" * 64,
                changed_paths=["src/parser.cpp"],
                failed_checks=["cpp_syntax"],
                verified_checks=4,
            )
            self.assertTrue(queued)
            events = MemorySyncOutbox(memory).pending()
            self.assertEqual(len(events), 1)
            event = events[0]
            self.assertEqual(event["event_type"], "verified_repair_pattern")
            self.assertEqual(event["payload"]["language"], "cpp")
            self.assertEqual(event["payload"]["topic"], "parser")
            self.assertEqual(event["payload"]["failure_class"], "syntax")
            self.assertNotIn("phase-03-task-02", str(event))
            self.assertNotIn("src/parser.cpp", str(event))
            self.assertNotIn("content", event["payload"])

    def test_missing_installation_id_keeps_pattern_local(self):
        with tempfile.TemporaryDirectory() as directory:
            memory = EngineeringMemory(Path(directory) / "journal.sqlite3")
            queued = enqueue_verified_repair_pattern(
                memory, installation_id="", task_id="phase-01-task-01",
                failure_fingerprint="c" * 64, repair_fingerprint="d" * 64,
                changed_paths=["src/main.py"], failed_checks=["pytest"], verified_checks=2,
            )
            self.assertFalse(queued)
            self.assertEqual(MemorySyncOutbox(memory).pending(), [])

if __name__ == "__main__":
    unittest.main()
