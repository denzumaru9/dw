import os
import unittest
from uuid import uuid4

from dw_memory_service.contracts import create_event_envelope
from dw_memory_service.db import apply_migrations, connect_database
from dw_memory_service.encryption import EncryptionKeyring
from dw_memory_service.events import ingest_event_batch
from dw_memory_service.snapshots import (
    SnapshotError,
    create_snapshot,
    load_latest_snapshot,
    record_memory_tombstone,
)


class MemorySnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise unittest.SkipTest("DATABASE_URL is required for PostgreSQL snapshot tests.")
        cls.database_url = database_url
        with connect_database(database_url) as connection:
            apply_migrations(connection)

    def setUp(self):
        self.connection = connect_database(self.database_url)
        self.connection.execute(
            """TRUNCATE TABLE dw_security_audit, dw_integrity_checkpoints,
               dw_memory_snapshots, dw_snapshot_heads, dw_memory_tombstones,
               dw_sync_cursors, dw_memory_events, dw_gateway_nonces,
               dw_installations RESTART IDENTITY CASCADE"""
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

    def add_event(self, sequence):
        event = create_event_envelope(
            event_id=str(uuid4()),
            installation_id="install-01",
            local_sequence=sequence,
            event_type="engineering_task",
            payload={"task_id": f"task-{sequence:02d}", "status": "completed"},
        )
        result = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=[event], keyring=self.keyring,
        )
        return result["accepted"][0]["server_sequence"]

    def test_snapshot_roundtrip_and_compare_and_swap_promotion(self):
        first_sequence = self.add_event(1)
        first = create_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            covered_server_sequence=first_sequence, payload={"materialized": "one", "tombstone_through_server_sequence": 0},
            expected_version=0, keyring=self.keyring,
        )
        loaded = load_latest_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            keyring=self.keyring,
        )
        self.assertEqual(loaded["payload"], {"materialized": "one", "tombstone_through_server_sequence": 0})
        self.assertEqual(loaded["snapshot_version"], 1)
        with self.assertRaises(SnapshotError) as stale:
            create_snapshot(
                self.connection, owner_id="owner-01", installation_id="install-01",
                covered_server_sequence=first_sequence, payload={"materialized": "stale", "tombstone_through_server_sequence": 0},
                expected_version=0, keyring=self.keyring,
            )
        self.assertEqual(stale.exception.status_code, 409)

        second_sequence = self.add_event(2)
        second = create_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            covered_server_sequence=second_sequence, payload={"materialized": "two", "tombstone_through_server_sequence": 0},
            expected_version=1, keyring=self.keyring,
        )
        self.assertEqual(second["snapshot_version"], 2)
        self.assertEqual(second["previous_snapshot_id"], first["snapshot_id"])
        self.assertEqual(load_latest_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            keyring=self.keyring,
        )["payload"], {"materialized": "two", "tombstone_through_server_sequence": 0})

    def test_new_snapshot_must_attest_to_current_tombstone_cutoff(self):
        first = self.add_event(1)
        second = self.add_event(2)
        record_memory_tombstone(
            self.connection, owner_id="owner-01", actor_installation_id="install-01",
            through_server_sequence=first, reason_code="owner_request",
        )
        with self.assertRaises(SnapshotError) as missing_marker:
            create_snapshot(
                self.connection, owner_id="owner-01", installation_id="install-01",
                covered_server_sequence=second,
                payload={"materialized": "unsafe"},
                expected_version=0, keyring=self.keyring,
            )
        self.assertEqual(missing_marker.exception.status_code, 409)
        create_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            covered_server_sequence=second,
            payload={"materialized": "safe", "tombstone_through_server_sequence": first},
            expected_version=0, keyring=self.keyring,
        )
        loaded = load_latest_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            keyring=self.keyring,
        )
        self.assertEqual(loaded["payload"]["tombstone_through_server_sequence"], first)

    def test_tombstone_invalidates_snapshots_at_or_before_owner_cutoff(self):
        sequence = self.add_event(1)
        create_snapshot(
            self.connection, owner_id="owner-01", installation_id="install-01",
            covered_server_sequence=sequence, payload={"materialized": "old", "tombstone_through_server_sequence": 0},
            expected_version=0, keyring=self.keyring,
        )
        record_memory_tombstone(
            self.connection, owner_id="owner-01", actor_installation_id="install-01",
            through_server_sequence=sequence, reason_code="owner_request",
        )
        with self.assertRaises(SnapshotError) as blocked:
            load_latest_snapshot(
                self.connection, owner_id="owner-01", installation_id="install-01",
                keyring=self.keyring,
            )
        self.assertEqual(blocked.exception.status_code, 410)


if __name__ == "__main__":
    unittest.main()
