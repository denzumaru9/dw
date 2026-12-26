"""Deterministic reducers and metadata-only quarantine for hosted memory events."""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import time
from contextlib import closing
from typing import Any

from .memory import EngineeringMemory, MemoryIntegrityError
from .memory_sync_contracts import (
    CURRENT_SCHEMA_VERSION,
    SyncContractError,
    canonical_json,
    validate_event_envelope,
)


class MemoryEventMerger:
    MAX_BATCH_EVENTS = 500

    def __init__(self, memory: EngineeringMemory):
        if not isinstance(memory, EngineeringMemory):
            raise TypeError("MemoryEventMerger requires an EngineeringMemory instance.")
        self.memory = memory
        with closing(self.memory._connect()) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_conflicts (
                    conflict_id TEXT PRIMARY KEY,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    field TEXT NOT NULL,
                    values_json TEXT NOT NULL,
                    event_ids_json TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('open','resolved')),
                    first_seen REAL NOT NULL,
                    last_seen REAL NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS sync_quarantine (
                    quarantine_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    schema_version INTEGER,
                    payload_digest TEXT NOT NULL,
                    server_sequence INTEGER,
                    reason TEXT NOT NULL,
                    received_at REAL NOT NULL,
                    UNIQUE(event_id,payload_digest,reason)
                )"""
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

    @staticmethod
    def _quarantine_metadata(value: Any, reason: str, server_sequence: int | None = None) -> dict[str, Any]:
        event_id = value.get("event_id") if isinstance(value, dict) else None
        if not isinstance(event_id, str) or not re.fullmatch(
            r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
            event_id,
        ):
            event_id = "unknown"
        schema_version = value.get("schema_version") if isinstance(value, dict) else None
        if isinstance(schema_version, bool) or not isinstance(schema_version, int):
            schema_version = None
        try:
            raw = canonical_json(value).encode("utf-8")
        except SyncContractError:
            raw = b"unserializable-event"
        payload_digest = hashlib.sha256(raw).hexdigest()
        quarantine_id = hashlib.sha256(
            f"{event_id}\n{schema_version}\n{payload_digest}\n{reason}".encode("utf-8")
        ).hexdigest()
        return {
            "quarantine_id": quarantine_id,
            "event_id": event_id,
            "schema_version": schema_version,
            "payload_digest": payload_digest,
            "server_sequence": server_sequence,
            "reason": reason,
        }

    @staticmethod
    def _latest_per_installation(events: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        latest: dict[str, dict[str, Any]] = {}
        for event in events:
            installation = event["installation_id"]
            current = latest.get(installation)
            if current is None or event["local_sequence"] > current["local_sequence"]:
                latest[installation] = event
        return latest

    @classmethod
    def _reduce_values(
        cls,
        events: list[dict[str, Any]],
        *,
        entity_type: str,
        entity_id: str,
        value_key: str,
    ) -> tuple[dict[str, Any], dict[str, Any] | None]:
        # Local sequence orders events within one installation. Without causal
        # parent references, differing latest values across installations are
        # concurrent and must remain explicit conflicts.
        latest = cls._latest_per_installation(events)
        values = sorted({item["payload"][value_key] for item in latest.values()}, key=str)
        conflict = len(values) > 1
        event_ids = sorted(item["event_id"] for item in events)
        latest_event_ids = sorted(item["event_id"] for item in latest.values())
        projection = {
            value_key: None if conflict else (values[0] if values else None),
            "conflict": conflict,
            "event_ids": event_ids,
            "latest_event_ids": latest_event_ids,
        }
        conflict_record = None
        if conflict:
            conflict_record = {
                "entity_type": entity_type,
                "entity_id": entity_id,
                "field": value_key,
                "values": values,
                "event_ids": latest_event_ids,
            }
        return projection, conflict_record

    def merge_events(self, records: list[dict[str, Any]]) -> dict[str, Any]:
        """Reduce a bounded event batch without timestamp-based last-write-wins."""
        if not isinstance(records, list) or len(records) > self.MAX_BATCH_EVENTS:
            raise ValueError("Merge batch must contain at most 500 records.")

        valid: list[dict[str, Any]] = []
        quarantined: list[dict[str, Any]] = []
        duplicates = 0
        candidates: list[dict[str, Any]] = []

        # Validate independently first. Identity/sequence collisions are grouped
        # afterwards so the result cannot depend on which record arrived first.
        for record in records:
            if not isinstance(record, dict) or set(record) != {"server_sequence", "envelope"}:
                sequence_hint = record.get("server_sequence") if isinstance(record, dict) else None
                if isinstance(sequence_hint, bool) or not isinstance(sequence_hint, int):
                    sequence_hint = None
                quarantined.append(self._quarantine_metadata(record, "invalid_record_shape", sequence_hint))
                continue
            server_sequence = record["server_sequence"]
            envelope = record["envelope"]
            if isinstance(server_sequence, bool) or not isinstance(server_sequence, int) or server_sequence < 1:
                quarantined.append(self._quarantine_metadata(envelope, "invalid_server_sequence"))
                continue
            if isinstance(envelope, dict):
                schema_version = envelope.get("schema_version")
                if (
                    isinstance(schema_version, bool)
                    or not isinstance(schema_version, int)
                    or schema_version != CURRENT_SCHEMA_VERSION
                ):
                    quarantined.append(self._quarantine_metadata(envelope, "unsupported_schema", server_sequence))
                    continue
            try:
                validate_event_envelope(envelope)
            except SyncContractError:
                quarantined.append(self._quarantine_metadata(envelope, "invalid_envelope", server_sequence))
                continue
            candidates.append({
                "event_id": envelope["event_id"],
                "event_type": envelope["event_type"],
                "installation_id": envelope["installation_id"],
                "local_sequence": envelope["local_sequence"],
                "server_sequence": server_sequence,
                "payload": envelope["payload"],
                "digest": envelope["digest"],
                "envelope": envelope,
            })

        by_event_id: dict[str, list[dict[str, Any]]] = {}
        for item in candidates:
            by_event_id.setdefault(item["event_id"], []).append(item)

        unique_events: list[dict[str, Any]] = []
        for event_id, group in sorted(by_event_id.items()):
            identities = {(item["digest"], item["server_sequence"]) for item in group}
            if len(identities) > 1:
                reason = (
                    "event_id_sequence_conflict"
                    if len({item["digest"] for item in group}) == 1
                    else "event_id_conflict"
                )
                for item in group:
                    quarantined.append(
                        self._quarantine_metadata(
                            item["envelope"],
                            reason,
                            None if reason == "event_id_sequence_conflict" else item["server_sequence"],
                        )
                    )
                continue
            duplicates += len(group) - 1
            unique_events.append(min(group, key=lambda item: item["server_sequence"]))

        by_local_sequence: dict[tuple[str, int], list[dict[str, Any]]] = {}
        for item in unique_events:
            key = (item["installation_id"], item["local_sequence"])
            by_local_sequence.setdefault(key, []).append(item)

        local_sequence_conflicts: set[str] = set()
        for group in by_local_sequence.values():
            if len(group) > 1:
                for item in group:
                    local_sequence_conflicts.add(item["event_id"])
                    quarantined.append(
                        self._quarantine_metadata(
                            item["envelope"], "local_sequence_conflict", item["server_sequence"]
                        )
                    )

        by_server_sequence: dict[int, list[dict[str, Any]]] = {}
        for item in unique_events:
            by_server_sequence.setdefault(item["server_sequence"], []).append(item)

        server_sequence_conflicts: set[str] = set()
        for group in by_server_sequence.values():
            if len(group) > 1:
                for item in group:
                    server_sequence_conflicts.add(item["event_id"])
                    quarantined.append(
                        self._quarantine_metadata(
                            item["envelope"], "server_sequence_conflict", item["server_sequence"]
                        )
                    )

        valid = [
            {key: value for key, value in item.items() if key != "envelope"}
            for item in unique_events
            if item["event_id"] not in server_sequence_conflicts
            and item["event_id"] not in local_sequence_conflicts
        ]

        valid.sort(key=lambda item: (
            item["installation_id"], item["local_sequence"],
            item["server_sequence"], item["event_id"],
        ))
        task_groups: dict[str, list[dict[str, Any]]] = {}
        validation_groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        phase_groups: dict[int, list[dict[str, Any]]] = {}
        decisions = set()
        repair_patterns: dict[str, dict[str, Any]] = {}
        for event in valid:
            payload = event["payload"]
            if event["event_type"] == "verified_repair_pattern":
                # Repair patterns are immutable, content-addressed metadata.
                # Deduplicate identical patterns without choosing a winner by arrival time.
                repair_patterns[canonical_json(payload)] = payload
            elif event["event_type"] == "engineering_task":
                task_groups.setdefault(payload["task_id"], []).append(event)
            elif event["event_type"] == "validation_result":
                validation_groups.setdefault(
                    (payload["task_id"], payload["check_id"]), []
                ).append(event)
            elif event["event_type"] == "phase_acceptance":
                phase_groups.setdefault(payload["phase"], []).append(event)
            elif event["event_type"] == "decision":
                decisions.add(payload["decision_id"])

        tasks = {}
        validations = {}
        phases = {}
        conflicts = []
        for task_id, events in sorted(task_groups.items()):
            projection, conflict = self._reduce_values(
                events, entity_type="engineering_task", entity_id=task_id, value_key="status"
            )
            tasks[task_id] = projection
            if conflict:
                conflicts.append(conflict)
        for key, events in sorted(validation_groups.items()):
            entity_id = f"{key[0]}:{key[1]}"
            projection, conflict = self._reduce_values(
                events, entity_type="validation_result", entity_id=entity_id, value_key="passed"
            )
            validations[entity_id] = projection
            if conflict:
                conflicts.append(conflict)
        for phase, events in sorted(phase_groups.items()):
            entity_id = str(phase)
            projection, conflict = self._reduce_values(
                events, entity_type="phase_acceptance", entity_id=entity_id, value_key="status"
            )
            phases[entity_id] = projection
            if conflict:
                conflicts.append(conflict)

        conflicts.sort(key=lambda item: (item["entity_type"], item["entity_id"], item["field"]))
        quarantined = list({item["quarantine_id"]: item for item in quarantined}.values())
        quarantined.sort(key=lambda item: (item["event_id"], item["reason"], item["payload_digest"], item["server_sequence"] or 0))
        with closing(self.memory._connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            self._verify_journal(db)
            for item in quarantined:
                db.execute(
                    """INSERT OR IGNORE INTO sync_quarantine(
                        quarantine_id,event_id,schema_version,payload_digest,server_sequence,reason,received_at
                    ) VALUES(?,?,?,?,?,?,?)""",
                    (
                        item["quarantine_id"], item["event_id"], item["schema_version"],
                        item["payload_digest"], item["server_sequence"], item["reason"], time.time(),
                    ),
                )
            for conflict in conflicts:
                conflict_id = hashlib.sha256(canonical_json(conflict).encode("utf-8")).hexdigest()
                now = time.time()
                db.execute(
                    """INSERT INTO sync_conflicts(
                        conflict_id,entity_type,entity_id,field,values_json,event_ids_json,
                        status,first_seen,last_seen
                    ) VALUES(?,?,?,?,?,?,'open',?,?)
                    ON CONFLICT(conflict_id) DO UPDATE SET last_seen=excluded.last_seen""",
                    (
                        conflict_id, conflict["entity_type"], conflict["entity_id"],
                        conflict["field"], canonical_json(conflict["values"]),
                        canonical_json(conflict["event_ids"]), now, now,
                    ),
                )
            db.commit()

        return {
            "events": [
                {key: event[key] for key in (
                    "event_id", "event_type", "installation_id", "local_sequence", "server_sequence"
                )}
                for event in valid
            ],
            "tasks": tasks,
            "validations": validations,
            "phases": phases,
            "decisions": sorted(decisions),
            "verified_repair_patterns": [
                repair_patterns[key] for key in sorted(repair_patterns)
            ],
            "conflicts": conflicts,
            "duplicates": duplicates,
            "quarantined": quarantined,
        }


    def conflict_records(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Conflict limit must be between 1 and 500.")
        with closing(self.memory._connect()) as db:
            rows = db.execute(
                """SELECT conflict_id,entity_type,entity_id,field,values_json,event_ids_json,
                          status,first_seen,last_seen
                   FROM sync_conflicts ORDER BY first_seen,conflict_id LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "conflict_id": row[0],
                "entity_type": row[1],
                "entity_id": row[2],
                "field": row[3],
                "values": json.loads(row[4]),
                "event_ids": json.loads(row[5]),
                "status": row[6],
                "first_seen": row[7],
                "last_seen": row[8],
            }
            for row in rows
        ]

    def quarantine_records(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("Quarantine limit must be between 1 and 500.")
        with closing(self.memory._connect()) as db:
            rows = db.execute(
                """SELECT event_id,schema_version,payload_digest,server_sequence,reason,received_at
                   FROM sync_quarantine ORDER BY received_at,quarantine_id LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "event_id": row[0],
                "schema_version": row[1],
                "payload_digest": row[2],
                "server_sequence": row[3],
                "reason": row[4],
                "received_at": row[5],
            }
            for row in rows
        ]
