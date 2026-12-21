import tempfile
import unittest
import uuid
from pathlib import Path

from dw_engine.memory_sync_contracts import create_event_envelope
from dw_engine.memory_sync_outbox import MemorySyncOutbox, OutboxError


class MemorySyncOutboxTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "sync.sqlite3"
        self.outbox = MemorySyncOutbox(self.path)
        self.event = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000010",
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-01", "status": "completed", "phase": 11},
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_and_identical_retry_are_idempotent(self):
        self.assertTrue(self.outbox.enqueue(self.event))
        self.assertFalse(self.outbox.enqueue(self.event))
        self.assertEqual([self.event], self.outbox.pending())
        self.assertEqual({"pending": 1, "synced": 0}, self.outbox.status())

    def test_same_event_id_with_different_content_is_rejected(self):
        self.outbox.enqueue(self.event)
        changed = create_event_envelope(
            event_id=self.event["event_id"],
            installation_id="install-01",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-02", "status": "completed"},
        )
        with self.assertRaises(OutboxError):
            self.outbox.enqueue(changed)

    def test_acknowledgement_is_idempotent_but_cursor_conflicts_fail(self):
        self.outbox.enqueue(self.event)
        self.outbox.mark_synced(self.event["event_id"], remote_cursor=5)
        self.outbox.mark_synced(self.event["event_id"], remote_cursor=5)
        with self.assertRaises(OutboxError):
            self.outbox.mark_synced(self.event["event_id"], remote_cursor=6)
        self.assertEqual({"pending": 0, "synced": 1}, self.outbox.status())
        self.assertEqual([], self.outbox.pending())

    def test_cannot_acknowledge_unknown_event_or_accept_bad_limit(self):
        with self.assertRaises(OutboxError):
            self.outbox.mark_synced(str(uuid.uuid4()), remote_cursor=1)
        for limit in (0, 501, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.outbox.pending(limit=limit)

    def test_rejects_tampered_event_before_persistence(self):
        tampered = dict(self.event, payload={"task_id": "task-02", "status": "completed"})
        with self.assertRaises(ValueError):
            self.outbox.enqueue(tampered)
        self.assertEqual({"pending": 0, "synced": 0}, self.outbox.status())


if __name__ == "__main__":
    unittest.main()
