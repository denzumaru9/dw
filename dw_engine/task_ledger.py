"""Durable idempotent task lifecycle ledger; it records state but never executes work."""
from __future__ import annotations

import hashlib
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable


class TaskLedgerError(RuntimeError):
    pass


# Only these explicitly transient failures may consume the bounded retry budget.
# Unknown and permanent failures fail closed and become blocked immediately.
_RETRYABLE_ERROR_KINDS = frozenset({
    "transient_io",
    "timeout",
    "provider_unavailable",
    "rate_limited",
    "worker_interrupted",
    "connection_reset",
    "temporary_network",
    "runtime_exception",
})


class TaskLedger:
    """Persist bounded task state, retries, evidence, and verified approval references."""

    def __init__(self, path: Path, *, approval_verifier: Callable[[str, str], bool] | None = None):
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.path.parent.is_symlink() or self.path.is_symlink():
            raise TaskLedgerError("Task ledger path cannot be a symbolic link.")
        if self.path.parent.stat().st_mode & 0o077:
            raise TaskLedgerError("Task ledger directory must be private (0700 or stricter).")
        self._approval_verifier = approval_verifier
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    risk TEXT NOT NULL,
                    approval_required INTEGER NOT NULL,
                    approval_ref_hash TEXT,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    max_attempts INTEGER NOT NULL,
                    last_error_kind TEXT,
                    evidence_ref TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS idx_task_status_updated ON tasks(status, updated_at)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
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

    @staticmethod
    def _validate_id(value: str, label: str, maximum: int = 96) -> str:
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1," + str(maximum) + r"}", value):
            raise ValueError(f"{label} must be a bounded identifier.")
        return value

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _record(row) -> dict:
        return {
            "task_id": row[0], "idempotency_key": row[1], "risk": row[2],
            "approval_required": bool(row[3]), "approval_ref_hash": row[4],
            "status": row[5], "attempts": row[6], "max_attempts": row[7],
            "last_error_kind": row[8], "evidence_ref": row[9],
            "created_at": row[10], "updated_at": row[11],
        }

    @staticmethod
    def _select(db, task_id: str):
        return db.execute(
            "SELECT task_id,idempotency_key,risk,approval_required,approval_ref_hash,status,"
            "attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at "
            "FROM tasks WHERE task_id=?",
            (task_id,),
        ).fetchone()

    def register(self, task_id: str, idempotency_key: str, *, risk: str = "normal",
                 approval_required: bool = False, max_attempts: int = 2) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        idempotency_key = self._validate_id(idempotency_key, "idempotency_key", 128)
        if risk not in {"low", "normal", "high", "critical"}:
            raise ValueError("Unknown task risk.")
        if not isinstance(approval_required, bool):
            raise ValueError("approval_required must be boolean.")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 3:
            raise ValueError("max_attempts must be 1..3.")
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing_key = db.execute("SELECT task_id FROM tasks WHERE idempotency_key=?", (idempotency_key,)).fetchone()
            if existing_key:
                if existing_key[0] != task_id:
                    raise TaskLedgerError("Idempotency key is already bound to a different task.")
                existing_task = self._select(db, task_id)
                if (existing_task[2] != risk or bool(existing_task[3]) != approval_required
                        or existing_task[7] != max_attempts):
                    raise TaskLedgerError("Idempotent task registration cannot change its risk or retry policy.")
                return self._record(existing_task)
            existing_task = self._select(db, task_id)
            if existing_task:
                if existing_task[1] != idempotency_key:
                    raise TaskLedgerError("Task id is already registered with a different idempotency key.")
                if (existing_task[2] != risk or bool(existing_task[3]) != approval_required
                        or existing_task[7] != max_attempts):
                    raise TaskLedgerError("Idempotent task registration cannot change its risk or retry policy.")
                return self._record(existing_task)
            db.execute(
                "INSERT INTO tasks(task_id,idempotency_key,risk,approval_required,status,attempts,"
                "max_attempts,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (task_id, idempotency_key, risk, int(approval_required), "queued", 0, max_attempts, now, now),
            )
            return self._record(self._select(db, task_id))

    def start(self, task_id: str, *, approval_ref: str | None = None) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        if approval_ref is not None and (
            not isinstance(approval_ref, str) or not re.fullmatch(r"owner-approval:[A-Za-z0-9_.:-]{1,96}", approval_ref)
        ):
            raise ValueError("Approval reference must be a non-secret owner-approval identifier.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            record = self._record(row)
            if record["status"] in {"running", "completed"}:
                return record
            if record["status"] not in {"queued", "needs_input"}:
                raise TaskLedgerError("Only queued or approval-pending tasks can be started.")
            if record["risk"] in {"high", "critical"}:
                db.execute("UPDATE tasks SET status='needs_input',last_error_kind='owner_controlled_risk',updated_at=? WHERE task_id=?",
                           (self._now(), task_id))
                return self._record(self._select(db, task_id))
            approval_hash = None
            if record["approval_required"]:
                approved = False
                if approval_ref and self._approval_verifier:
                    try:
                        approved = bool(self._approval_verifier(task_id, approval_ref))
                    except Exception:
                        approved = False
                if not approved:
                    db.execute("UPDATE tasks SET status='needs_input',last_error_kind='verified_owner_approval_required',updated_at=? WHERE task_id=?",
                               (self._now(), task_id))
                    return self._record(self._select(db, task_id))
                approval_hash = hashlib.sha256(approval_ref.encode("utf-8")).hexdigest()
            db.execute(
                "UPDATE tasks SET status='running',attempts=attempts+1,approval_ref_hash=?,"
                "last_error_kind=NULL,updated_at=? WHERE task_id=? AND status IN ('queued','needs_input')",
                (approval_hash, self._now(), task_id),
            )
            return self._record(self._select(db, task_id))

    def complete(self, task_id: str, evidence_ref: str) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        if not isinstance(evidence_ref, str) or not evidence_ref.strip() or len(evidence_ref) > 300 or "\n" in evidence_ref:
            raise ValueError("A bounded single-line evidence reference is required.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            if row[5] == "completed":
                if row[9] != evidence_ref.strip():
                    raise TaskLedgerError("Completed task evidence is immutable and cannot be replaced.")
                return self._record(row)
            if row[5] != "running":
                raise TaskLedgerError("Only running tasks can be completed.")
            db.execute("UPDATE tasks SET status='completed',evidence_ref=?,updated_at=? WHERE task_id=?",
                       (evidence_ref.strip(), self._now(), task_id))
            return self._record(self._select(db, task_id))

    def fail(self, task_id: str, error_kind: str) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        error_kind = self._validate_id(error_kind, "error_kind", 64)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            if row[5] != "running":
                raise TaskLedgerError("Only running tasks can be failed.")
            retryable = error_kind in _RETRYABLE_ERROR_KINDS
            status = "failed" if retryable and row[6] < row[7] else "blocked"
            db.execute("UPDATE tasks SET status=?,last_error_kind=?,updated_at=? WHERE task_id=?",
                       (status, error_kind, self._now(), task_id))
            return self._record(self._select(db, task_id))

    def retry(self, task_id: str) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            if (row[5] != "failed" or row[6] >= row[7]
                    or row[8] not in _RETRYABLE_ERROR_KINDS):
                raise TaskLedgerError("Retry budget is exhausted or failure is not explicitly retryable.")
            db.execute("UPDATE tasks SET status='queued',updated_at=? WHERE task_id=?",
                       (self._now(), task_id))
            return self._record(self._select(db, task_id))

    def cancel(self, task_id: str) -> dict:
        task_id = self._validate_id(task_id, "task_id")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            if row[5] == "cancelled":
                return self._record(row)
            if row[5] not in {"queued", "needs_input", "failed"}:
                raise TaskLedgerError("Only queued, approval-pending, or failed tasks can be cancelled.")
            db.execute("UPDATE tasks SET status='cancelled',updated_at=? WHERE task_id=?",
                       (self._now(), task_id))
            return self._record(self._select(db, task_id))

    def heartbeat(self, task_id: str) -> dict:
        """Refresh the lease timestamp for a task that is still actively running."""
        task_id = self._validate_id(task_id, "task_id")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._select(db, task_id)
            if row is None:
                raise KeyError("Unknown task.")
            if row[5] != "running":
                raise TaskLedgerError("Only running tasks can refresh their lease.")
            db.execute("UPDATE tasks SET updated_at=? WHERE task_id=? AND status='running'",
                       (self._now(), task_id))
            return self._record(self._select(db, task_id))

    def recover_stale_running(self, *, stale_after_seconds: int = 900,
                              now: datetime | None = None) -> list[dict]:
        """Fail closed on abandoned leases; never silently restart interrupted work."""
        if isinstance(stale_after_seconds, bool) or not isinstance(stale_after_seconds, int) or not 1 <= stale_after_seconds <= 86400:
            raise ValueError("stale_after_seconds must be 1..86400.")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("now must be timezone-aware.")
        cutoff = current - timedelta(seconds=stale_after_seconds)
        recovered = []
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            rows = db.execute("SELECT task_id,updated_at FROM tasks WHERE status='running'").fetchall()
            for task_id, updated_at in rows:
                try:
                    lease_time = datetime.fromisoformat(updated_at)
                    if lease_time.tzinfo is None:
                        lease_time = lease_time.replace(tzinfo=timezone.utc)
                except (TypeError, ValueError):
                    lease_time = datetime.min.replace(tzinfo=timezone.utc)
                if lease_time > cutoff:
                    continue
                row = self._select(db, task_id)
                status = "failed" if row[6] < row[7] else "blocked"
                db.execute(
                    "UPDATE tasks SET status=?,last_error_kind='worker_interrupted',updated_at=? "
                    "WHERE task_id=? AND status='running'",
                    (status, current.isoformat(), task_id),
                )
                recovered.append(self._record(self._select(db, task_id)))
        return recovered

    def export_snapshot(self) -> dict:
        """Export bounded task state without storing raw approval references."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT task_id,idempotency_key,risk,approval_required,approval_ref_hash,status,"
                "attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at "
                "FROM tasks ORDER BY task_id ASC"
            ).fetchall()
        return {"schema_version": 1, "tasks": [self._record(row) for row in rows]}

    def restore_snapshot(self, snapshot: dict, *, now: datetime | None = None) -> dict:
        """Restore into a fresh ledger and convert interrupted running tasks to fail-closed states."""
        if not isinstance(snapshot, dict) or set(snapshot) != {"schema_version", "tasks"}:
            raise TaskLedgerError("Task ledger snapshot shape is invalid.")
        if snapshot.get("schema_version") != 1 or not isinstance(snapshot.get("tasks"), list):
            raise TaskLedgerError("Task ledger snapshot version is unsupported.")
        tasks = snapshot["tasks"]
        if len(tasks) > 500:
            raise TaskLedgerError("Task ledger snapshot exceeds the task limit.")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            raise ValueError("now must be timezone-aware.")
        required = {"task_id", "idempotency_key", "risk", "approval_required", "approval_ref_hash",
                    "status", "attempts", "max_attempts", "last_error_kind", "evidence_ref",
                    "created_at", "updated_at"}
        statuses = {"queued", "running", "needs_input", "failed", "blocked", "completed", "cancelled"}
        restored, interrupted = [], 0
        for item in tasks:
            if not isinstance(item, dict) or set(item) != required:
                raise TaskLedgerError("Task ledger snapshot record is malformed.")
            task_id = self._validate_id(item["task_id"], "task_id")
            key = self._validate_id(item["idempotency_key"], "idempotency_key", 128)
            if item["risk"] not in {"low", "normal", "high", "critical"}:
                raise TaskLedgerError("Task ledger snapshot risk is invalid.")
            if not isinstance(item["approval_required"], bool):
                raise TaskLedgerError("Task ledger snapshot approval flag is invalid.")
            approval_hash = item["approval_ref_hash"]
            if approval_hash is not None and (not isinstance(approval_hash, str)
                    or not re.fullmatch(r"[0-9a-f]{64}", approval_hash)):
                raise TaskLedgerError("Task ledger snapshot approval digest is invalid.")
            status = item["status"]
            if status not in statuses:
                raise TaskLedgerError("Task ledger snapshot status is invalid.")
            attempts, maximum = item["attempts"], item["max_attempts"]
            if (isinstance(attempts, bool) or not isinstance(attempts, int) or attempts < 0
                    or isinstance(maximum, bool) or not isinstance(maximum, int)
                    or not 1 <= maximum <= 3 or attempts > maximum):
                raise TaskLedgerError("Task ledger snapshot retry counters are invalid.")
            error_kind = item["last_error_kind"]
            if error_kind is not None:
                error_kind = self._validate_id(error_kind, "error_kind", 64)
            evidence = item["evidence_ref"]
            if evidence is not None and (not isinstance(evidence, str) or not evidence.strip()
                    or len(evidence) > 300 or "\\n" in evidence):
                raise TaskLedgerError("Task ledger snapshot evidence reference is invalid.")
            times = []
            for field in ("created_at", "updated_at"):
                value = item[field]
                if not isinstance(value, str) or len(value) > 64:
                    raise TaskLedgerError("Task ledger snapshot timestamp is invalid.")
                try:
                    parsed = datetime.fromisoformat(value)
                except ValueError:
                    raise TaskLedgerError("Task ledger snapshot timestamp is invalid.") from None
                if parsed.tzinfo is None:
                    raise TaskLedgerError("Task ledger snapshot timestamp must include a timezone.")
                times.append(value)
            if status == "running":
                status = "blocked" if attempts >= maximum else "failed"
                error_kind = "worker_interrupted"
                times[1] = current.isoformat()
                interrupted += 1
            restored.append((task_id, key, item["risk"], int(item["approval_required"]), approval_hash,
                             status, attempts, maximum, error_kind, evidence, times[0], times[1]))
        if len({row[0] for row in restored}) != len(restored) or len({row[1] for row in restored}) != len(restored):
            raise TaskLedgerError("Task ledger snapshot contains duplicate identifiers.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM tasks LIMIT 1").fetchone():
                raise TaskLedgerError("Task ledger restore requires a fresh local ledger.")
            db.executemany(
                "INSERT INTO tasks(task_id,idempotency_key,risk,approval_required,approval_ref_hash,status,"
                "attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", restored,
            )
        return {"restored": len(restored), "interrupted": interrupted}

    def get(self, task_id: str) -> dict | None:
        task_id = self._validate_id(task_id, "task_id")
        with self._connect() as db:
            row = self._select(db, task_id)
        return self._record(row) if row else None

    def status_summary(self) -> dict:
        """Return aggregate lifecycle counts without exposing task payloads or evidence."""
        statuses = (
            "queued", "running", "needs_input", "failed",
            "blocked", "completed", "cancelled",
        )
        with self._connect() as db:
            rows = db.execute(
                "SELECT status,COUNT(*) FROM tasks GROUP BY status"
            ).fetchall()
        observed = {status: count for status, count in rows}
        counts = {status: int(observed.get(status, 0)) for status in statuses}
        return {
            "total": sum(counts.values()),
            "by_status": counts,
            "active": counts["queued"] + counts["running"],
            "attention_required": counts["needs_input"] + counts["failed"] + counts["blocked"],
            "terminal": counts["completed"] + counts["cancelled"],
        }

    def list(self, *, status: str | None = None, limit: int = 100) -> list[dict]:
        if status is not None and status not in {"queued", "running", "needs_input", "failed", "blocked", "completed", "cancelled"}:
            raise ValueError("Unknown task status.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Task list limit must be 1..500.")
        with self._connect() as db:
            query = "SELECT task_id,idempotency_key,risk,approval_required,approval_ref_hash,status,attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at FROM tasks"
            if status is None:
                rows = db.execute(query + " ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
            else:
                rows = db.execute(query + " WHERE status=? ORDER BY updated_at DESC LIMIT ?", (status, limit)).fetchall()
        return [self._record(row) for row in rows]
