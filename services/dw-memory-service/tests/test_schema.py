import os
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

import psycopg
from psycopg import errors

from dw_memory_service.db import MigrationError, apply_migrations, connect_database


class MemoryServiceSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.database_url = os.environ.get("DATABASE_URL")
        if not cls.database_url:
            raise unittest.SkipTest("DATABASE_URL is required for isolated PostgreSQL schema tests.")
        cls.connection = connect_database(cls.database_url)
        apply_migrations(cls.connection)
        cls.connection.close()

    def setUp(self):
        self.connection = connect_database(self.database_url)
        self.connection.execute(
            """TRUNCATE TABLE
                dw_security_audit,
                dw_integrity_checkpoints,
                dw_memory_snapshots,
                dw_sync_cursors,
                dw_memory_events,
                dw_gateway_nonces,
                dw_installations
               RESTART IDENTITY CASCADE"""
        )
        self.connection.commit()

    def tearDown(self):
        self.connection.close()

    def add_installation(self, installation_id="install-01", owner_id="owner-01"):
        self.connection.execute(
            """INSERT INTO dw_installations
               (installation_id, owner_id, token_sha256, status)
               VALUES (%s, %s, %s, 'active')""",
            (installation_id, owner_id, "a" * 64),
        )
        self.connection.commit()

    def add_event(self, *, event_id=None, installation_id="install-01", owner_id="owner-01", local_sequence=1):
        return self.connection.execute(
            """INSERT INTO dw_memory_events
               (event_id, owner_id, installation_id, local_sequence, event_type,
                schema_version, payload_ciphertext, payload_nonce, encryption_key_id,
                payload_digest, client_event_digest, previous_event_digest, event_digest)
               VALUES (%s, %s, %s, %s, 'engineering_task', 1,
                       %s, %s, 'enc-v1', %s, %s, %s, %s)
               RETURNING server_sequence""",
            (
                event_id or uuid4(),
                owner_id,
                installation_id,
                local_sequence,
                b"ciphertext",
                b"n" * 12,
                "b" * 64,
                "c" * 64,
                "0" * 64,
                "d" * 64,
            ),
        ).fetchone()[0]

    def test_migrations_create_all_required_tables_and_are_idempotent(self):
        expected = {
            "dw_installations",
            "dw_gateway_nonces",
            "dw_memory_events",
            "dw_memory_snapshots",
            "dw_sync_cursors",
            "dw_integrity_checkpoints",
            "dw_security_audit",
            "dw_snapshot_heads",
            "dw_memory_tombstones",
            "dw_schema_migrations",
        }
        actual = {
            row[0] for row in self.connection.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema=current_schema()"
            ).fetchall()
        }
        self.assertTrue(expected.issubset(actual))
        apply_migrations(self.connection)
        self.assertEqual(
            3,
            self.connection.execute("SELECT COUNT(*) FROM dw_schema_migrations").fetchone()[0],
        )
        with tempfile.TemporaryDirectory() as directory:
            changed = Path(directory) / "001_initial.sql"
            changed.write_text("-- changed applied migration", encoding="utf-8")
            with self.assertRaises(MigrationError):
                apply_migrations(self.connection, Path(directory))

    def test_installation_ids_and_token_hashes_are_unique_and_status_is_constrained(self):
        self.add_installation()
        with self.assertRaises(errors.UniqueViolation):
            with self.connection.transaction():
                self.connection.execute(
                    """INSERT INTO dw_installations
                       (installation_id, owner_id, token_sha256, status)
                       VALUES ('install-02', 'owner-01', %s, 'active')""",
                    ("a" * 64,),
                )
        with self.assertRaises(errors.CheckViolation):
            with self.connection.transaction():
                self.connection.execute(
                    """INSERT INTO dw_installations
                       (installation_id, owner_id, token_sha256, status)
                       VALUES ('install-02', 'owner-01', %s, 'unknown')""",
                    ("b" * 64,),
                )
        with self.assertRaises(errors.CheckViolation):
            with self.connection.transaction():
                self.connection.execute(
                    """INSERT INTO dw_installations
                       (installation_id, owner_id, token_sha256, status)
                       VALUES ('install-03', 'owner-01', %s, 'revoked')""",
                    ("c" * 64,),
                )

    def test_events_cannot_claim_another_installations_owner_scope(self):
        self.add_installation()
        with self.assertRaises(errors.ForeignKeyViolation):
            with self.connection.transaction():
                self.add_event(owner_id="owner-02")

    def test_gateway_nonce_is_unique_per_installation(self):
        self.add_installation()
        nonce = uuid4()
        values = ("install-01", nonce, "dw-gateway-v1", 1_800_000_000, 1_800_000_600)
        self.connection.execute(
            """INSERT INTO dw_gateway_nonces
               (installation_id, nonce, gateway_key_id, issued_at, expires_at)
               VALUES (%s, %s, %s, to_timestamp(%s), to_timestamp(%s))""",
            values,
        )
        self.connection.commit()
        with self.assertRaises(errors.UniqueViolation):
            with self.connection.transaction():
                self.connection.execute(
                    """INSERT INTO dw_gateway_nonces
                       (installation_id, nonce, gateway_key_id, issued_at, expires_at)
                       VALUES (%s, %s, %s, to_timestamp(%s), to_timestamp(%s))""",
                    values,
                )

    def test_events_are_unique_by_event_id_and_installation_sequence(self):
        self.add_installation()
        duplicate_event_id = uuid4()
        self.add_event(event_id=duplicate_event_id, local_sequence=1)
        self.connection.commit()
        with self.assertRaises(errors.UniqueViolation):
            with self.connection.transaction():
                self.add_event(event_id=duplicate_event_id, local_sequence=2)
        with self.assertRaises(errors.UniqueViolation):
            with self.connection.transaction():
                self.add_event(event_id=uuid4(), local_sequence=1)

    def test_memory_events_are_append_only(self):
        self.add_installation()
        server_sequence = self.add_event()
        self.connection.commit()
        with self.assertRaises(errors.RaiseException):
            with self.connection.transaction():
                self.connection.execute(
                    "UPDATE dw_memory_events SET event_type='decision' WHERE server_sequence=%s",
                    (server_sequence,),
                )
        with self.assertRaises(errors.RaiseException):
            with self.connection.transaction():
                self.connection.execute(
                    "DELETE FROM dw_memory_events WHERE server_sequence=%s",
                    (server_sequence,),
                )

    def test_audit_table_has_no_payload_or_raw_body_column(self):
        columns = {
            row[0] for row in self.connection.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema=current_schema() AND table_name='dw_security_audit'"""
            ).fetchall()
        }
        self.assertNotIn("payload", columns)
        self.assertNotIn("body", columns)
        self.assertNotIn("request_body", columns)

    def test_snapshot_and_event_tables_store_ciphertext_not_plaintext_payload(self):
        event_columns = {
            row[0] for row in self.connection.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema=current_schema() AND table_name='dw_memory_events'"""
            ).fetchall()
        }
        snapshot_columns = {
            row[0] for row in self.connection.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema=current_schema() AND table_name='dw_memory_snapshots'"""
            ).fetchall()
        }
        self.assertIn("payload_ciphertext", event_columns)
        self.assertNotIn("payload_json", event_columns)
        self.assertIn("payload_ciphertext", snapshot_columns)
        self.assertNotIn("payload_json", snapshot_columns)


if __name__ == "__main__":
    unittest.main()
