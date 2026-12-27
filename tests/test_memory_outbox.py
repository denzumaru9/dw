import sqlite3
import tempfile
import unittest
from pathlib import Path

from dw_engine.memory import EngineeringMemory, MemoryIntegrityError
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

    def test_rejects_tampered_envelopes_and_invalid_pending_limits(self):
        tampered = dict(self.event, payload={"task_id": "task-99", "status": "completed"})
        with self.assertRaises(ValueError):
            self.outbox.enqueue(tampered)
        self.assertEqual(0, self.memory.verify())
        self.outbox.enqueue(self.event)
        for limit in (0, 501, True):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                self.outbox.pending(limit=limit)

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

    def test_upload_acknowledgement_batch_rolls_back_on_existing_sequence_conflict(self):
        self.outbox.enqueue(self.event)
        self.outbox.mark_uploaded(self.event["event_id"], server_sequence=7)
        second = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000028",
            installation_id="install-01",
            local_sequence=2,
            event_type="engineering_task",
            payload={"task_id": "task-28", "status": "completed"},
        )
        third = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000029",
            installation_id="install-01",
            local_sequence=3,
            event_type="engineering_task",
            payload={"task_id": "task-29", "status": "completed"},
        )
        self.outbox.enqueue(second)
        self.outbox.enqueue(third)

        with self.assertRaises(OutboxConflictError):
            self.outbox.mark_uploaded_batch([
                {"event_id": second["event_id"], "server_sequence": 8},
                {"event_id": third["event_id"], "server_sequence": 7},
            ])

        self.assertEqual({"pending": 2, "uploaded": 1}, self.outbox.status())
        self.assertEqual(3, self.memory.verify())

    def test_download_batch_and_cursor_commit_atomically_and_replay_safely(self):
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000022",
            installation_id="install-remote",
            local_sequence=4,
            event_type="engineering_task",
            payload={"task_id": "task-22", "status": "completed"},
        )
        batch = [{"server_sequence": 5, "envelope": remote}]
        self.assertTrue(self.outbox.apply_download_batch(
            "install-01", batch, expected_cursor=0, new_cursor=5
        ))
        self.assertEqual(5, self.outbox.download_cursor("install-01"))
        self.assertEqual(1, self.memory.verify())
        self.assertFalse(self.outbox.apply_download_batch(
            "install-01", batch, expected_cursor=0, new_cursor=5
        ))
        self.assertEqual(1, self.memory.verify())

    def test_download_batch_rolls_back_all_events_and_cursor_on_invalid_record(self):
        valid = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000023",
            installation_id="install-remote",
            local_sequence=5,
            event_type="engineering_task",
            payload={"task_id": "task-23", "status": "completed"},
        )
        invalid = dict(valid, event_id="not-a-uuid")
        with self.assertRaises(ValueError):
            self.outbox.apply_download_batch(
                "install-01",
                [
                    {"server_sequence": 6, "envelope": valid},
                    {"server_sequence": 7, "envelope": invalid},
                ],
                expected_cursor=0,
                new_cursor=7,
            )
        self.assertEqual(0, self.outbox.download_cursor("install-01"))
        self.assertEqual(0, self.memory.verify())

    def test_download_batch_rolls_back_when_later_event_conflicts(self):
        first = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000027",
            installation_id="install-remote",
            local_sequence=9,
            event_type="engineering_task",
            payload={"task_id": "task-27", "status": "completed"},
        )
        conflicting = create_event_envelope(
            event_id=first["event_id"],
            installation_id="install-remote",
            local_sequence=10,
            event_type="engineering_task",
            payload={"task_id": "task-28", "status": "completed"},
        )
        with self.assertRaises(OutboxConflictError):
            self.outbox.apply_download_batch(
                "install-01",
                [
                    {"server_sequence": 9, "envelope": first},
                    {"server_sequence": 10, "envelope": conflicting},
                ],
                expected_cursor=0,
                new_cursor=10,
            )
        self.assertEqual(0, self.outbox.download_cursor("install-01"))
        self.assertEqual(0, self.memory.verify())

    def test_owner_tombstone_reconciliation_hides_affected_events_and_advances_cursor(self):
        self.outbox.enqueue(self.event)
        self.outbox.mark_uploaded(self.event["event_id"], server_sequence=4)
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000091",
            installation_id="install-remote",
            local_sequence=1,
            event_type="engineering_task",
            payload={"task_id": "task-91", "status": "completed"},
        )
        self.outbox.apply_download_batch(
            "install-01", [{"server_sequence": 3, "envelope": remote}],
            expected_cursor=0, new_cursor=3,
        )
        self.assertEqual(1, len(self.outbox.active_downloaded_events("install-01")))
        result = self.outbox.reconcile_tombstone("install-01", through_server_sequence=4)
        self.assertEqual(4, result["through_server_sequence"])
        self.assertEqual(1, result["tombstoned_inbox"])
        self.assertEqual(1, result["tombstoned_outbox"])
        self.assertEqual(4, self.outbox.download_cursor("install-01"))
        self.assertEqual(4, self.outbox.reconciled_tombstone_cutoff("install-01"))
        self.assertEqual([], self.outbox.active_downloaded_events("install-01"))
        # Logical invalidation does not erase the append-only audit journal.
        self.assertEqual(3, self.memory.verify())
        self.assertEqual({"pending": 0, "uploaded": 1}, self.outbox.status())

    def test_tombstone_reconciliation_is_idempotent_and_cannot_regress(self):
        first = self.outbox.reconcile_tombstone("install-01", through_server_sequence=5)
        again = self.outbox.reconcile_tombstone("install-01", through_server_sequence=5)
        self.assertEqual(first, again)
        with self.assertRaises(OutboxConflictError):
            self.outbox.reconcile_tombstone("install-01", through_server_sequence=4)
        self.assertEqual(5, self.outbox.reconciled_tombstone_cutoff("install-01"))

    def test_integrity_failure_blocks_pending_upload_and_acknowledgement(self):
        self.outbox.enqueue(self.event)
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"value":"tampered"}',))
        with self.assertRaises(MemoryIntegrityError):
            self.outbox.pending()
        with self.assertRaises(MemoryIntegrityError):
            self.outbox.mark_uploaded(self.event["event_id"], server_sequence=9)
        self.assertEqual({"pending": 1, "uploaded": 0}, self.outbox.status())

    def test_integrity_failure_blocks_upload_and_remote_application(self):
        self.memory.append("preexisting", {"value": "original"})
        with sqlite3.connect(self.path) as db:
            db.execute("UPDATE events SET payload=? WHERE seq=1", ('{"value":"tampered"}',))
        with self.assertRaises(MemoryIntegrityError):
            self.outbox.enqueue(self.event)
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000026",
            installation_id="install-remote",
            local_sequence=8,
            event_type="engineering_task",
            payload={"task_id": "task-26", "status": "completed"},
        )
        with self.assertRaises(MemoryIntegrityError):
            self.outbox.apply_download_batch(
                "install-01",
                [{"server_sequence": 8, "envelope": remote}],
                expected_cursor=0,
                new_cursor=8,
            )
        self.assertEqual(0, self.outbox.download_cursor("install-01"))
        self.assertEqual({"pending": 0, "uploaded": 0}, self.outbox.status())

    def test_download_cursor_rejects_stale_expected_value_and_regression(self):
        remote = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000024",
            installation_id="install-remote",
            local_sequence=6,
            event_type="engineering_task",
            payload={"task_id": "task-24", "status": "completed"},
        )
        batch = [{"server_sequence": 5, "envelope": remote}]
        self.outbox.apply_download_batch("install-01", batch, expected_cursor=0, new_cursor=5)
        later = create_event_envelope(
            event_id="00000000-0000-4000-8000-000000000025",
            installation_id="install-remote",
            local_sequence=7,
            event_type="engineering_task",
            payload={"task_id": "task-25", "status": "completed"},
        )
        with self.assertRaises(OutboxConflictError):
            self.outbox.apply_download_batch(
                "install-01",
                [{"server_sequence": 6, "envelope": later}],
                expected_cursor=0,
                new_cursor=6,
            )
        with self.assertRaises(ValueError):
            self.outbox.apply_download_batch("install-01", batch, expected_cursor=5, new_cursor=4)
        self.assertEqual(5, self.outbox.download_cursor("install-01"))


if __name__ == "__main__":
    unittest.main()
