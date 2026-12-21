import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory
from dw_engine.memory_sync_contracts import create_event_envelope
from dw_engine.memory_outbox import MemorySyncOutbox, OutboxConflictError


class TransactionalMemoryOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "memory.sqlite"
        self.memory = EngineeringMemory(self.path)
        self.outbox = MemorySyncOutbox(self.memory)
        self.event = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000020",
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-20", "status": "completed", "phase": 11},
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_commits_journal_and_outbox_atomically(self):
        self.assertTrue(self.outbox.enqueue(self.event))
        self.assertEqual(1, self.memory.verify())
        journal = self.memory.events()
        self.assertEqual("hosted_memory_sync_event", journal[0]["kind"])
        self.assertEqual([self.event], self.outbox.pending())
        self.assertEqual({"pending": 1, "uploaded": 0}, self.outbox.status())

    def test_identical_retry_does_not_duplicate_journal_or_outbox(self):
        self.assertTrue(self.outbox.enqueue(self.event))
        self.assertFalse(self.outbox.enqueue(self.event))
        self.assertEqual(1, self.memory.verify())
        self.assertEqual({"pending": 1, "uploaded": 0}, self.outbox.status())

    def test_same_event_id_with_changed_content_is_rejected(self):
        self.outbox.enqueue(self.event)
        changed = create_event_envelope(
            event_id=self.event["event_id"],
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-21", "status": "completed"},
        )
        with self.assertRaises(OutboxConflictError):
            self.outbox.enqueue(changed)
        self.assertEqual(1, self.memory.verify())

    def test_installation_sequence_cannot_be_reused(self):
        self.outbox.enqueue(self.event)
        another = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000021",
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-21", "status": "completed"},
        )
        with self.assertRaises(OutboxConflictError):
            self.outbox.enqueue(another)
        self.assertEqual(1, self.memory.verify())

    def test_pending_upload_survives_reopen(self):
        self.outbox.enqueue(self.event)
        reopened = EngineeringMemory(self.path)
        reopened_outbox = MemorySyncOutbox(reopened)
        self.assertEqual([self.event], reopened_outbox.pending())
        self.assertEqual(1, reopened.verify())

    def test_upload_ack_is_idempotent_and_rejects_cursor_conflict(self):
        self.outbox.enqueue(self.event)
        self.outbox.mark_uploaded(self.event["event_id"], server_sequence=7)
        self.outbox.mark_uploaded(self.event["event_id"], server_sequence=7)
        with self.assertRaises(OutboxConflictError):
            self.outbox.mark_uploaded(self.event["event_id"], server_sequence=8)
        self.assertEqual({"pending": 0, "uploaded": 1}, self.outbox.status())

    def test_download_cursor_uses_compare_and_swap_and_never_regresses(self):
        self.assertEqual(0, self.outbox.download_cursor("install-01"))
        self.outbox.advance_download_cursor("install-01", expected=0, new=5)
        self.assertEqual(5, self.outbox.download_cursor("install-01"))
        with self.assertRaises(OutboxConflictError):
            self.outbox.advance_download_cursor("install-01", expected=0, new=6)
        with self.assertRaises(ValueError):
            self.outbox.advance_download_cursor("install-01", expected=5, new=4)
        self.assertEqual(5, self.outbox.download_cursor("install-01"))


if __name__ == "__main__":
    unittest.main()
