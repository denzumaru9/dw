import hashlib
import unittest
from uuid import uuid4

from dw_memory_service.contracts import canonical_json, create_event_envelope
from dw_memory_service.db import apply_migrations, connect_database
from dw_memory_service.encryption import EncryptionKeyring
from dw_memory_service.snapshots import SnapshotError, record_memory_tombstone
from dw_memory_service.events import (
    MemoryEventError,
    download_events,
    ingest_event_batch,
    read_sync_state,
)


class MemoryEventApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise unittest.SkipTest("DATABASE_URL is required for PostgreSQL memory API tests.")
        cls.database_url = database_url
        with connect_database(database_url) as connection:
            apply_migrations(connection)

    def setUp(self):
        self.connection = connect_database(self.database_url)
        self.connection.execute(
            """TRUNCATE TABLE dw_security_audit, dw_integrity_checkpoints,
               dw_memory_snapshots, dw_sync_cursors, dw_memory_events,
               dw_gateway_nonces, dw_installations RESTART IDENTITY CASCADE"""
        )
        self.connection.execute(
            """INSERT INTO dw_installations
               (installation_id, owner_id, token_sha256, status)
               VALUES ('install-01', 'owner-01', %s, 'active')""",
            ("a" * 64,),
        )
        self.connection.commit()
        self.keyring = EncryptionKeyring({"enc-v1": bytes(range(32))}, "enc-v1")

    def tearDown(self):
        self.connection.close()

    def make_event(self, sequence=1, *, installation_id="install-01", status="completed"):
        return create_event_envelope(
            event_id=str(uuid4()),
            installation_id=installation_id,
            local_sequence=sequence,
            event_type="engineering_task",
            payload={"task_id": f"task-{sequence:02d}", "status": status},
        )

    def test_ingests_encrypts_and_downloads_owner_events(self):
        event = self.make_event()
        result = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=[event], keyring=self.keyring,
        )
        self.assertEqual(result["last_accepted_local_sequence"], 1)
        self.assertFalse(result["accepted"][0]["duplicate"])
        stored = self.connection.execute(
            "SELECT payload_ciphertext FROM dw_memory_events"
        ).fetchone()[0]
        self.assertNotIn(b"completed", bytes(stored))
        page = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=0, limit=10, keyring=self.keyring,
        )
        self.assertEqual(page["events"][0]["envelope"], event)
        self.assertEqual(page["next_cursor"], 1)

    def test_identical_event_retry_is_idempotent_and_changed_content_conflicts(self):
        event = self.make_event()
        first = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=[event], keyring=self.keyring,
        )
        retry = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=[event], keyring=self.keyring,
        )
        self.assertEqual(first["accepted"][0]["server_sequence"], retry["accepted"][0]["server_sequence"])
        self.assertTrue(retry["accepted"][0]["duplicate"])
        changed = dict(event)
        changed["payload"] = {"task_id": "task-01", "status": "blocked"}
        unsigned = {key: value for key, value in changed.items() if key != "digest"}
        changed["digest"] = hashlib.sha256(canonical_json(unsigned).encode()).hexdigest()
        with self.assertRaises(MemoryEventError) as caught:
            ingest_event_batch(
                self.connection, owner_id="owner-01", installation_id="install-01",
                events=[changed], keyring=self.keyring,
            )
        self.assertEqual(caught.exception.status_code, 409)

    def test_batch_sequence_gap_rolls_back_all_events_and_cursor(self):
        first = self.make_event(1)
        third = self.make_event(3)
        with self.assertRaises(MemoryEventError):
            ingest_event_batch(
                self.connection, owner_id="owner-01", installation_id="install-01",
                events=[first, third], keyring=self.keyring,
            )
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM dw_memory_events").fetchone()[0], 0)
        self.assertEqual(read_sync_state(
            self.connection, owner_id="owner-01", installation_id="install-01"
        )["last_accepted_local_sequence"], 0)

    def test_rejects_cross_installation_upload_and_owner_access(self):
        event = self.make_event(installation_id="install-02")
        with self.assertRaises(MemoryEventError) as caught:
            ingest_event_batch(
                self.connection, owner_id="owner-01", installation_id="install-01",
                events=[event], keyring=self.keyring,
            )
        self.assertEqual(caught.exception.status_code, 403)
        with self.assertRaises(MemoryEventError) as denied:
            download_events(
                self.connection, owner_id="owner-02", installation_id="install-01",
                after=0, limit=10, keyring=self.keyring,
            )
        self.assertEqual(denied.exception.status_code, 403)


    def test_pagination_reports_more_only_when_an_extra_event_exists(self):
        events = [self.make_event(1), self.make_event(2)]
        ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=events, keyring=self.keyring,
        )
        first = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=0, limit=1, keyring=self.keyring,
        )
        self.assertTrue(first["has_more"])
        self.assertEqual(first["next_cursor"], 1)
        second = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=first["next_cursor"], limit=1, keyring=self.keyring,
        )
        self.assertFalse(second["has_more"])
        self.assertEqual(second["next_cursor"], 2)


    def test_download_retry_returns_page_cursor_not_server_high_water_mark(self):
        events = [self.make_event(1), self.make_event(2)]
        ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=events, keyring=self.keyring,
        )
        # Simulate a prior response committed server-side whose local cursor
        # acknowledgement was lost. The retry must return the first page's
        # cursor, not the persisted high-water mark from the lost response.
        lost_response = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=0, limit=2, keyring=self.keyring,
        )
        self.assertEqual(2, lost_response["next_cursor"])
        retry = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=0, limit=1, keyring=self.keyring,
        )
        self.assertEqual([events[0]["event_id"]], [item["envelope"]["event_id"] for item in retry["events"]])
        self.assertEqual(1, retry["next_cursor"])

    def test_owner_tombstone_hides_old_events_and_blocks_replay_without_deleting_history(self):
        first = self.make_event(1)
        second = self.make_event(2)
        accepted = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=[first, second], keyring=self.keyring,
        )
        cutoff = accepted["accepted"][0]["server_sequence"]
        record_memory_tombstone(
            self.connection, owner_id="owner-01", actor_installation_id="install-01",
            through_server_sequence=cutoff, reason_code="owner_request",
        )
        page = download_events(
            self.connection, owner_id="owner-01", installation_id="install-01",
            after=0, limit=10, keyring=self.keyring,
        )
        self.assertEqual([item["envelope"]["event_id"] for item in page["events"]], [second["event_id"]])
        self.assertEqual(page["tombstone_through_server_sequence"], cutoff)
        with self.assertRaises(MemoryEventError) as replay:
            ingest_event_batch(
                self.connection, owner_id="owner-01", installation_id="install-01",
                events=[first], keyring=self.keyring,
            )
        self.assertEqual(replay.exception.status_code, 410)
        self.assertEqual(self.connection.execute("SELECT COUNT(*) FROM dw_memory_events").fetchone()[0], 2)

    def test_rejects_invalid_batch_limits_and_page_bounds(self):
        with self.assertRaises(MemoryEventError):
            ingest_event_batch(
                self.connection, owner_id="owner-01", installation_id="install-01",
                events=[], keyring=self.keyring,
            )
        with self.assertRaises(MemoryEventError):
            download_events(
                self.connection, owner_id="owner-01", installation_id="install-01",
                after=0, limit=501, keyring=self.keyring,
            )


if __name__ == "__main__":
    unittest.main()
