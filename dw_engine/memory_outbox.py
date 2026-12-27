"""Transactional outbox and download cursor sharing DW's local SQLite journal."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from typing import Any

from .memory import EngineeringMemory, MemoryIntegrityError
from .memory_sync_contracts import canonical_json, validate_event_envelope


class OutboxConflictError(RuntimeError):
    """Raised when an event identity or synchronization cursor conflicts."""


class MemorySyncOutbox:
    """Keep journal events, upload queue, inbox, and download cursor in one DB."""

    def __init__(self, memory: EngineeringMemory):
        if not isinstance(memory, EngineeringMemory):
            raise TypeError("MemorySyncOutbox requires an EngineeringMemory instance.")
        self.memory = memory
        with closing(self.memory._connect()) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_outbox (
                    event_id TEXT PRIMARY KEY,
                    installation_id TEXT NOT NULL,
                    local_sequence INTEGER NOT NULL,
                    digest TEXT NOT NULL,
                    envelope TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('pending','uploaded')),
                    server_sequence INTEGER UNIQUE,
                    created_at REAL NOT NULL,
                    UNIQUE(installation_id, local_sequence)
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_inbox (
                    event_id TEXT PRIMARY KEY,
                    installation_id TEXT NOT NULL,
                    digest TEXT NOT NULL,
                    envelope TEXT NOT NULL,
                    server_sequence INTEGER NOT NULL UNIQUE,
                    received_at REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_cursors (
                    installation_id TEXT PRIMARY KEY,
                    download_cursor INTEGER NOT NULL CHECK(download_cursor >= 0),
                    updated_at REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_tombstone_acknowledgements (
                    installation_id TEXT PRIMARY KEY,
                    through_server_sequence INTEGER NOT NULL CHECK(through_server_sequence >= 1),
                    confirmed_at REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_tombstoned_events (
                    installation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    server_sequence INTEGER NOT NULL CHECK(server_sequence >= 1),
                    tombstone_cutoff INTEGER NOT NULL CHECK(tombstone_cutoff >= server_sequence),
                    recorded_at REAL NOT NULL,
                    PRIMARY KEY(installation_id,event_id)
                )"""
            )

    @staticmethod
    def _append_journal(db: sqlite3.Connection, kind: str, payload: dict[str, Any]) -> None:
        row = db.execute(
            "SELECT event_hash FROM events ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        previous = row[0] if row else "0" * 64
        timestamp = time.time()
        body = canonical_json(payload)
        digest = hashlib.sha256(
            f"{previous}\n{timestamp:.6f}\n{kind}\n{body}".encode("utf-8")
        ).hexdigest()
        db.execute(
            "INSERT INTO events(ts,kind,payload,previous_hash,event_hash) VALUES(?,?,?,?,?)",
            (timestamp, kind, body, previous, digest),
        )

    @staticmethod
    def _verify_journal(db: sqlite3.Connection) -> int:
        rows = db.execute(
            "SELECT ts,kind,payload,previous_hash,event_hash FROM events ORDER BY seq"
        ).fetchall()
        previous = "0" * 64
        for timestamp, kind, payload, stored_previous, stored_digest in rows:
            expected = hashlib.sha256(
                f"{previous}\n{timestamp:.6f}\n{kind}\n{payload}".encode("utf-8")
            ).hexdigest()
            if stored_previous != previous or stored_digest != expected:
                raise MemoryIntegrityError("Memory hash-chain integrity check failed.")
            previous = stored_digest
        return len(rows)

    def enqueue(self, envelope: dict[str, Any]) -> bool:
        """Atomically append a local journal event and enqueue its sync envelope."""
        validate_event_envelope(envelope)
        encoded = canonical_json(envelope)
        event_id = envelope["event_id"]
        installation_id = envelope["installation_id"]
        local_sequence = envelope["local_sequence"]
        with closing(self.memory._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._verify_journal(db)
            existing = db.execute(
                "SELECT digest,envelope FROM sync_outbox WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if existing:
                if existing != (envelope["digest"], encoded):
                    db.rollback()
                    raise OutboxConflictError("Event ID already exists with different content.")
                db.commit()
                return False
            sequence = db.execute(
                "SELECT event_id FROM sync_outbox WHERE installation_id=? AND local_sequence=?",
                (installation_id, local_sequence),
            ).fetchone()
            if sequence:
                db.rollback()
                raise OutboxConflictError("Installation local sequence is already assigned.")
            latest = db.execute(
                "SELECT MAX(local_sequence) FROM sync_outbox WHERE installation_id=?",
                (installation_id,),
            ).fetchone()[0]
            if latest is not None and local_sequence <= latest:
                db.rollback()
                raise OutboxConflictError("Installation local sequence must increase.")
            self._append_journal(db, "hosted_memory_sync_event", envelope)
            db.execute(
                """INSERT INTO sync_outbox(
                    event_id,installation_id,local_sequence,digest,envelope,state,created_at
                ) VALUES(?,?,?,?,?,'pending',?)""",
                (event_id, installation_id, local_sequence, envelope["digest"], encoded, time.time()),
            )
            db.commit()
            return True

    def pending(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Pending limit must be an integer from 1 to 500.")
        with closing(self.memory._connect()) as db:
            self._verify_journal(db)
            rows = db.execute(
                "SELECT envelope FROM sync_outbox WHERE state='pending' ORDER BY created_at,event_id LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for (encoded,) in rows:
            envelope = json.loads(encoded)
            validate_event_envelope(envelope)
            result.append(envelope)
        return result

    def mark_uploaded(self, event_id: str, *, server_sequence: int) -> None:
        """Idempotently acknowledge one outbox event."""
        self.mark_uploaded_batch([{"event_id": event_id, "server_sequence": server_sequence}])

    def mark_uploaded_batch(self, acknowledgements: list[dict[str, Any]]) -> None:
        """Atomically apply a complete, validated upload acknowledgement batch."""
        if not isinstance(acknowledgements, list) or len(acknowledgements) > 500:
            raise ValueError("Upload acknowledgement batch must contain at most 500 records.")
        if not acknowledgements:
            return

        normalized = []
        event_ids: set[str] = set()
        server_sequences: set[int] = set()
        for item in acknowledgements:
            if not isinstance(item, dict) or set(item) != {"event_id", "server_sequence"}:
                raise ValueError("Upload acknowledgement record has an invalid shape.")
            event_id = item["event_id"]
            sequence = item["server_sequence"]
            if (
                not isinstance(event_id, str)
                or not event_id
                or event_id in event_ids
                or isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or sequence < 1
                or sequence in server_sequences
            ):
                raise ValueError("Upload acknowledgement identities or sequences are invalid.")
            event_ids.add(event_id)
            server_sequences.add(sequence)
            normalized.append((event_id, sequence))

        with closing(self.memory._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._verify_journal(db)
            pending_updates = []
            for event_id, sequence in normalized:
                row = db.execute(
                    "SELECT state,server_sequence FROM sync_outbox WHERE event_id=?",
                    (event_id,),
                ).fetchone()
                if row is None:
                    db.rollback()
                    raise OutboxConflictError("Cannot acknowledge an event absent from the outbox.")
                if row[0] == "uploaded":
                    if row[1] != sequence:
                        db.rollback()
                        raise OutboxConflictError("Event was already uploaded with a different server sequence.")
                    continue
                assigned = db.execute(
                    "SELECT event_id FROM sync_outbox WHERE server_sequence=? AND event_id<>?",
                    (sequence, event_id),
                ).fetchone()
                if assigned is not None:
                    db.rollback()
                    raise OutboxConflictError("Server sequence is already assigned to another event.")
                pending_updates.append((sequence, event_id))

            try:
                for sequence, event_id in pending_updates:
                    cursor = db.execute(
                        "UPDATE sync_outbox SET state='uploaded',server_sequence=? "
                        "WHERE event_id=? AND state='pending'",
                        (sequence, event_id),
                    )
                    if cursor.rowcount != 1:
                        db.rollback()
                        raise OutboxConflictError("Outbox state changed during acknowledgement.")
            except sqlite3.IntegrityError as exc:
                db.rollback()
                raise OutboxConflictError("Upload acknowledgement conflicts with stored server sequences.") from exc
            db.commit()

    def download_cursor(self, installation_id: str) -> int:
        with closing(self.memory._connect()) as db:
            row = db.execute(
                "SELECT download_cursor FROM sync_cursors WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
        return row[0] if row else 0

    def apply_download_batch(
        self,
        installation_id: str,
        batch: list[dict[str, Any]],
        *,
        expected_cursor: int,
        new_cursor: int,
    ) -> bool:
        """Apply downloaded events and advance their cursor in one transaction.

        An identical replay after a lost acknowledgement is treated as success
        without duplicating the local journal.
        """
        if not isinstance(installation_id, str) or not installation_id:
            raise ValueError("Installation ID is required.")
        for value in (expected_cursor, new_cursor):
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("Download cursors must be non-negative integers.")
        if new_cursor < expected_cursor:
            raise ValueError("Download cursor cannot regress.")
        if not isinstance(batch, list) or len(batch) > 500:
            raise ValueError("Download batch must contain at most 500 records.")
        normalized = []
        previous_sequence = expected_cursor
        for item in batch:
            if not isinstance(item, dict) or set(item) != {"server_sequence", "envelope"}:
                raise ValueError("Downloaded event record has an invalid shape.")
            sequence = item["server_sequence"]
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence <= previous_sequence:
                raise ValueError("Downloaded server sequences must be strictly increasing.")
            validate_event_envelope(item["envelope"])
            normalized.append((sequence, item["envelope"], canonical_json(item["envelope"])))
            previous_sequence = sequence
        if normalized and previous_sequence != new_cursor:
            raise ValueError("New cursor must equal the final downloaded server sequence.")
        if not normalized and new_cursor != expected_cursor:
            raise ValueError("An empty download batch cannot advance the cursor.")

        with closing(self.memory._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._verify_journal(db)
            current_row = db.execute(
                "SELECT download_cursor FROM sync_cursors WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
            current = current_row[0] if current_row else 0
            if current != expected_cursor:
                if current == new_cursor:
                    for sequence, envelope, encoded in normalized:
                        existing = db.execute(
                            "SELECT digest,envelope,server_sequence FROM sync_inbox WHERE event_id=?",
                            (envelope["event_id"],),
                        ).fetchone()
                        if existing != (envelope["digest"], encoded, sequence):
                            db.rollback()
                            raise OutboxConflictError("Download replay does not match the committed batch.")
                    db.commit()
                    return False
                db.rollback()
                raise OutboxConflictError("Download cursor changed; refresh sync state before retrying.")

            for sequence, envelope, encoded in normalized:
                existing = db.execute(
                    "SELECT digest,envelope,server_sequence FROM sync_inbox WHERE event_id=?",
                    (envelope["event_id"],),
                ).fetchone()
                if existing:
                    if existing != (envelope["digest"], encoded, sequence):
                        db.rollback()
                        raise OutboxConflictError("Downloaded event ID conflicts with stored content.")
                    continue
                self._append_journal(db, "hosted_memory_remote_event", envelope)
                db.execute(
                    """INSERT INTO sync_inbox(
                        event_id,installation_id,digest,envelope,server_sequence,received_at
                    ) VALUES(?,?,?,?,?,?)""",
                    (
                        envelope["event_id"], installation_id, envelope["digest"],
                        encoded, sequence, time.time(),
                    ),
                )
            db.execute(
                """INSERT INTO sync_cursors(installation_id,download_cursor,updated_at)
                   VALUES(?,?,?)
                   ON CONFLICT(installation_id) DO UPDATE SET
                   download_cursor=excluded.download_cursor,updated_at=excluded.updated_at""",
                (installation_id, new_cursor, time.time()),
            )
            db.commit()
            return True

    def reconciled_tombstone_cutoff(self, installation_id: str) -> int:
        if not isinstance(installation_id, str) or not installation_id:
            raise ValueError("Installation ID is required.")
        with closing(self.memory._connect()) as db:
            row = db.execute(
                "SELECT through_server_sequence FROM sync_tombstone_acknowledgements WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
        return int(row[0]) if row else 0

    def reconcile_tombstone(self, installation_id: str, *, through_server_sequence: int) -> dict[str, int]:
        """Owner-confirm a server cutoff and hide affected local sync events without erasing history."""
        if not isinstance(installation_id, str) or not installation_id:
            raise ValueError("Installation ID is required.")
        if (
            isinstance(through_server_sequence, bool)
            or not isinstance(through_server_sequence, int)
            or through_server_sequence < 1
        ):
            raise ValueError("Tombstone cutoff must be a positive integer.")
        with closing(self.memory._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._verify_journal(db)
            current_row = db.execute(
                "SELECT through_server_sequence FROM sync_tombstone_acknowledgements WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
            current = int(current_row[0]) if current_row else 0
            if through_server_sequence < current:
                db.rollback()
                raise OutboxConflictError("Tombstone acknowledgement cannot regress.")
            if through_server_sequence == current:
                db.commit()
                return {"through_server_sequence": current, "tombstoned_inbox": 0, "tombstoned_outbox": 0}
            inbox = db.execute(
                "SELECT event_id,server_sequence FROM sync_inbox WHERE installation_id=? AND server_sequence<=?",
                (installation_id, through_server_sequence),
            ).fetchall()
            outbox = db.execute(
                "SELECT event_id,server_sequence FROM sync_outbox WHERE installation_id=? AND state='uploaded' AND server_sequence<=?",
                (installation_id, through_server_sequence),
            ).fetchall()
            now = time.time()
            for event_id, sequence in [*inbox, *outbox]:
                db.execute(
                    """INSERT OR IGNORE INTO sync_tombstoned_events
                       (installation_id,event_id,server_sequence,tombstone_cutoff,recorded_at)
                       VALUES(?,?,?,?,?)""",
                    (installation_id, event_id, sequence, through_server_sequence, now),
                )
            db.execute(
                """INSERT INTO sync_tombstone_acknowledgements
                   (installation_id,through_server_sequence,confirmed_at)
                   VALUES(?,?,?)
                   ON CONFLICT(installation_id) DO UPDATE SET
                   through_server_sequence=excluded.through_server_sequence,
                   confirmed_at=excluded.confirmed_at""",
                (installation_id, through_server_sequence, now),
            )
            cursor_row = db.execute(
                "SELECT download_cursor FROM sync_cursors WHERE installation_id=?",
                (installation_id,),
            ).fetchone()
            cursor = int(cursor_row[0]) if cursor_row else 0
            if cursor < through_server_sequence:
                db.execute(
                    """INSERT INTO sync_cursors(installation_id,download_cursor,updated_at)
                       VALUES(?,?,?)
                       ON CONFLICT(installation_id) DO UPDATE SET
                       download_cursor=excluded.download_cursor,updated_at=excluded.updated_at""",
                    (installation_id, through_server_sequence, now),
                )
            self._append_journal(db, "hosted_memory_tombstone_reconciled", {
                "installation_id": installation_id,
                "through_server_sequence": through_server_sequence,
                "tombstoned_inbox": len(inbox),
                "tombstoned_outbox": len(outbox),
                "history_physically_deleted": False,
            })
            db.commit()
        return {
            "through_server_sequence": through_server_sequence,
            "tombstoned_inbox": len(inbox),
            "tombstoned_outbox": len(outbox),
        }

    def active_downloaded_events(self, installation_id: str, *, limit: int = 500) -> list[dict[str, Any]]:
        if not isinstance(installation_id, str) or not installation_id:
            raise ValueError("Installation ID is required.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("Active event limit must be between 1 and 1000.")
        with closing(self.memory._connect()) as db:
            self._verify_journal(db)
            rows = db.execute(
                """SELECT i.event_id,i.server_sequence,i.envelope
                   FROM sync_inbox AS i
                   LEFT JOIN sync_tombstoned_events AS t
                     ON t.installation_id=i.installation_id AND t.event_id=i.event_id
                   WHERE i.installation_id=? AND t.event_id IS NULL
                   ORDER BY i.server_sequence LIMIT ?""",
                (installation_id, limit),
            ).fetchall()
        return [
            {"event_id": row[0], "server_sequence": row[1], "envelope": json.loads(row[2])}
            for row in rows
        ]

    def status(self) -> dict[str, int]:
        with closing(self.memory._connect()) as db:
            rows = db.execute(
                "SELECT state,COUNT(*) FROM sync_outbox GROUP BY state"
            ).fetchall()
        counts = {"pending": 0, "uploaded": 0}
        counts.update({state: count for state, count in rows})
        return counts
