"""Durable local outbox for optional DW hosted-memory synchronization.

No network access or background worker is provided here. The caller must
explicitly opt in and supply a separately authenticated transport.
"""
from __future__ import annotations

import json
from contextlib import closing
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from dw_engine.memory_sync_contracts import (
    SyncContractError,
    canonical_json,
    validate_event_envelope,
)


class OutboxError(RuntimeError):
    """Raised when the durable sync outbox cannot safely accept an operation."""


class MemorySyncOutbox:
    def __init__(self, database_path: Path):
        self.path = Path(database_path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.is_symlink():
            raise OutboxError("Outbox database cannot be a symbolic link.")
        with closing(self._connect()) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_outbox (
                    event_id TEXT PRIMARY KEY,
                    digest TEXT NOT NULL,
                    envelope TEXT NOT NULL,
                    state TEXT NOT NULL CHECK(state IN ('pending','synced')),
                    remote_cursor INTEGER,
                    created_at REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )"""
            )
            db.execute(
                "INSERT OR IGNORE INTO sync_metadata(key,value) VALUES('schema_version','1')"
            )
            version = db.execute(
                "SELECT value FROM sync_metadata WHERE key='schema_version'"
            ).fetchone()
            if version is None or version[0] != "1":
                raise OutboxError("Unsupported local sync outbox schema version.")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA busy_timeout=30000")
        try:
            os.chmod(self.path, 0o600)
            for suffix in ("-wal", "-shm"):
                sidecar = Path(str(self.path) + suffix)
                if sidecar.exists() and not sidecar.is_symlink():
                    os.chmod(sidecar, 0o600)
        except OSError:
            db.close()
            raise
        return db

    def enqueue(self, envelope: dict[str, Any]) -> bool:
        """Persist one validated event; return False for an identical retry."""
        try:
            validate_event_envelope(envelope)
        except SyncContractError:
            raise
        encoded = canonical_json(envelope)
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT digest,envelope FROM sync_outbox WHERE event_id=?",
                (envelope["event_id"],),
            ).fetchone()
            if row:
                if row[0] != envelope["digest"] or row[1] != encoded:
                    db.rollback()
                    raise OutboxError("Event ID already exists with different content.")
                db.commit()
                return False
            db.execute(
                "INSERT INTO sync_outbox(event_id,digest,envelope,state,created_at) VALUES(?,?,?,'pending',?)",
                (envelope["event_id"], envelope["digest"], encoded, time.time()),
            )
            db.commit()
            return True

    def pending(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Pending limit must be an integer from 1 to 500.")
        with closing(self._connect()) as db:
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

    def mark_synced(self, event_id: str, *, remote_cursor: int) -> None:
        if isinstance(remote_cursor, bool) or not isinstance(remote_cursor, int) or remote_cursor < 1:
            raise ValueError("Remote cursor must be a positive integer.")
        with closing(self._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT state,remote_cursor FROM sync_outbox WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if row is None:
                db.rollback()
                raise OutboxError("Cannot acknowledge an event absent from the outbox.")
            if row[0] == "synced":
                if row[1] != remote_cursor:
                    db.rollback()
                    raise OutboxError("Event was already acknowledged with a different cursor.")
                db.commit()
                return
            db.execute(
                "UPDATE sync_outbox SET state='synced',remote_cursor=? WHERE event_id=?",
                (remote_cursor, event_id),
            )
            db.commit()

    def status(self) -> dict[str, int]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT state,COUNT(*) FROM sync_outbox GROUP BY state"
            ).fetchall()
        counts = {"pending": 0, "synced": 0}
        counts.update({state: count for state, count in rows})
        return counts
