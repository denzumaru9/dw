from __future__ import annotations

from contextlib import closing
import sqlite3
from pathlib import Path


SCHEMA = Path(__file__).with_name("0001_d1_schema.sql").read_text(encoding="utf-8")


def main() -> None:
    with closing(sqlite3.connect(":memory:", isolation_level=None)) as db:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        db.executescript(Path(__file__).with_name("0002_terminal_mailbox.sql").read_text(encoding="utf-8"))

        tables = {
            row[0]
            for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        required = {
            "dw_schema_migrations",
            "dw_installations",
            "dw_gateway_nonces",
            "dw_memory_events",
            "dw_memory_snapshots",
            "dw_snapshot_heads",
            "dw_memory_tombstones",
            "dw_sync_cursors",
            "dw_integrity_checkpoints",
            "dw_security_audit",
        }
        assert required <= tables, required - tables
        assert "dw_terminal_messages" in tables
        assert db.execute("SELECT version FROM dw_schema_migrations ORDER BY version").fetchall() == [("0001",), ("0002",)]
        assert db.execute("SELECT schema_fingerprint FROM dw_schema_migrations WHERE version=?", ("0002",)).fetchone() == ("a0c60012ebf7c98887cde38b5c8760f79463d1db6cb289bef7d1853b32709d16",)
        fingerprint = db.execute(
            "SELECT schema_fingerprint FROM dw_schema_migrations WHERE version='0001'"
        ).fetchone()
        assert fingerprint == ("c4ce1b9ca9f6aa8457437bcb5d5e440389499fb570474fc8b68264167d9377c4",)

        db.execute(
            "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) "
            "VALUES (?, ?, ?, 'active')",
            ("install-01", "owner-01", "a" * 64),
        )
        db.execute(
            "INSERT INTO dw_sync_cursors (installation_id, owner_id) VALUES (?, ?)",
            ("install-01", "owner-01"),
        )

        event_sql = (
            "INSERT INTO dw_memory_events "
            "(event_id, owner_id, installation_id, local_sequence, event_type, schema_version, "
            "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, "
            "client_event_digest, previous_event_digest, event_digest) "
            "SELECT ?, ?, ?, ?, 'decision', 1, ?, ?, 'test-v1', ?, ?, ?, ? "
            "WHERE changes() = 1 AND EXISTS "
            "(SELECT 1 FROM dw_sync_cursors WHERE installation_id=? AND owner_id=? AND last_accepted_local_sequence=?) "
            "AND EXISTS (SELECT 1 FROM dw_installations WHERE installation_id=? AND owner_id=? AND status='active') "
            "RETURNING server_sequence"
        )

        db.execute("BEGIN IMMEDIATE")
        cursor = db.execute(
            "UPDATE dw_sync_cursors SET last_accepted_local_sequence=1 "
            "WHERE installation_id=? AND owner_id=? AND last_accepted_local_sequence=0 "
            "RETURNING last_accepted_local_sequence",
            ("install-01", "owner-01"),
        )
        assert cursor.fetchone() == (1,)
        inserted = db.execute(
            event_sql,
            (
                "00000000-0000-4000-8000-000000000001",
                "owner-01",
                "install-01",
                1,
                sqlite3.Binary(b"ciphertext"),
                sqlite3.Binary(b"0" * 12),
                "b" * 64,
                "c" * 64,
                "d" * 64,
                "e" * 64,
                "install-01",
                "owner-01",
                1,
                "install-01",
                "owner-01",
            ),
        )
        assert inserted.fetchone() is not None
        db.execute("COMMIT")

        # A stale CAS must not insert another event even though the cursor exists.
        db.execute("BEGIN IMMEDIATE")
        stale = db.execute(
            "UPDATE dw_sync_cursors SET last_accepted_local_sequence=2 "
            "WHERE installation_id=? AND owner_id=? AND last_accepted_local_sequence=0 "
            "RETURNING last_accepted_local_sequence",
            ("install-01", "owner-01"),
        )
        assert stale.fetchone() is None
        skipped = db.execute(
            event_sql,
            (
                "00000000-0000-4000-8000-000000000002",
                "owner-01",
                "install-01",
                2,
                sqlite3.Binary(b"ciphertext"),
                sqlite3.Binary(b"1" * 12),
                "f" * 64,
                "g" * 64,
                "h" * 64,
                "i" * 64,
                "install-01",
                "owner-01",
                2,
                "install-01",
                "owner-01",
            ),
        )
        assert skipped.fetchone() is None
        db.execute("COMMIT")
        assert db.execute("SELECT COUNT(*) FROM dw_memory_events").fetchone()[0] == 1

        snapshot_id = "00000000-0000-4000-8000-000000000010"
        db.execute(
            "INSERT INTO dw_memory_snapshots "
            "(snapshot_id, owner_id, installation_id, schema_version, covered_server_sequence, "
            "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, snapshot_version, "
            "previous_snapshot_id, tombstone_through_server_sequence) "
            "VALUES (?, ?, ?, 1, 1, ?, ?, 'test-v1', ?, 1, NULL, 0)",
            (snapshot_id, "owner-01", "install-01", sqlite3.Binary(b"snapshot"),
             sqlite3.Binary(b"2" * 12), "a" * 64),
        )
        db.execute(
            "INSERT INTO dw_snapshot_heads (installation_id, owner_id, snapshot_id, snapshot_version, covered_server_sequence) "
            "VALUES (?, ?, ?, 1, 1)",
            ("install-01", "owner-01", snapshot_id),
        )
        try:
            db.execute(
                "INSERT INTO dw_memory_snapshots "
                "(snapshot_id, owner_id, installation_id, schema_version, covered_server_sequence, "
                "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, snapshot_version, "
                "previous_snapshot_id, tombstone_through_server_sequence) "
                "VALUES (?, ?, ?, 1, 1, ?, ?, 'test-v1', ?, 1, NULL, 0)",
                ("00000000-0000-4000-8000-000000000011", "owner-01", "install-01",
                 sqlite3.Binary(b"snapshot"), sqlite3.Binary(b"3" * 12), "b" * 64),
            )
        except sqlite3.IntegrityError as exc:
            assert "snapshot_version_conflict" in str(exc)
        else:
            raise AssertionError("snapshot version guard did not reject a stale head")

        try:
            db.execute("UPDATE dw_memory_events SET event_type='decision' WHERE local_sequence=1")
        except sqlite3.IntegrityError as exc:
            assert "append-only" in str(exc)
        else:
            raise AssertionError("event immutability trigger did not reject UPDATE")

        try:
            db.execute(
                "INSERT INTO dw_gateway_nonces (installation_id, nonce, gateway_key_id, issued_at, expires_at) "
                "VALUES (?, ?, ?, ?, ?)",
                ("install-01", "00000000-0000-4000-8000-000000000099", "installation-v1", 10, 9),
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("nonce expiry CHECK was not enforced")

        print("D1 schema SQLite compatibility and cursor CAS checks passed.")


    if __name__ == "__main__":
        main()
