import os
import unittest
from uuid import uuid4

from dw_memory_service.contracts import create_event_envelope
from dw_memory_service.db import apply_migrations, connect_database
from dw_memory_service.encryption import EncryptionKeyring
from dw_memory_service.events import ingest_event_batch
from dw_memory_service.integrity import (
    IntegrityError,
    create_integrity_checkpoint,
    verify_event_chain,
    verify_integrity_checkpoint,
)


class MemoryIntegrityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        database_url = os.environ.get("DATABASE_URL")
        if not database_url:
            raise unittest.SkipTest("DATABASE_URL is required for PostgreSQL integrity tests.")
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

    def add_events(self):
        events = [
            create_event_envelope(
                event_id=str(uuid4()), installation_id="install-01",
                local_sequence=sequence, event_type="engineering_task",
                payload={"task_id": f"task-{sequence:02d}", "status": "completed"},
            )
            for sequence in (1, 2)
        ]
        result = ingest_event_batch(
            self.connection, owner_id="owner-01", installation_id="install-01",
            events=events, keyring=self.keyring,
        )
        return result["accepted"][0]["server_sequence"], result["accepted"][1]["server_sequence"]

    def test_chain_verification_and_checkpoint_are_repeatable(self):
        first, last = self.add_events()
        chain = verify_event_chain(
            self.connection, owner_id="owner-01", installation_id="install-01",
            through_server_sequence=last,
        )
        self.assertEqual(chain["event_count"], 2)
        checkpoint = create_integrity_checkpoint(
            self.connection, owner_id="owner-01", installation_id="install-01",
            first_server_sequence=first, last_server_sequence=last,
        )
        repeated = create_integrity_checkpoint(
            self.connection, owner_id="owner-01", installation_id="install-01",
            first_server_sequence=first, last_server_sequence=last,
        )
        self.assertEqual(checkpoint["checkpoint_id"], repeated["checkpoint_id"])
        self.assertTrue(verify_integrity_checkpoint(
            self.connection, owner_id="owner-01", installation_id="install-01",
            checkpoint_id=checkpoint["checkpoint_id"],
        )["valid"])

    def test_chain_rejects_non_event_cursor_and_checkpoint_invalid_ranges(self):
        self.add_events()
        with self.assertRaises(IntegrityError):
            verify_event_chain(
                self.connection, owner_id="owner-01", installation_id="install-01",
                through_server_sequence=999,
            )
        with self.assertRaises(IntegrityError):
            create_integrity_checkpoint(
                self.connection, owner_id="owner-01", installation_id="install-01",
                first_server_sequence=0, last_server_sequence=1,
            )


if __name__ == "__main__":
    unittest.main()
