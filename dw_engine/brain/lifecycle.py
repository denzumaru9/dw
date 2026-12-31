"""Durable, idempotent lifecycle adapter for the existing Brain ObjectiveEngine.

This module owns operation journaling only. ObjectiveEngine remains the sole
owner of objective definitions, dependencies, states, and evidence.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict
from typing import Callable, Iterable

from .contracts import EvidenceRecord, Objective
from .objectives import ObjectiveEngine, ObjectiveState


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def objective_fingerprint(objective: Objective) -> str:
    payload = {
        "id": objective.id,
        "title": objective.title,
        "description": objective.description,
        "acceptance": list(objective.acceptance),
        "depends_on": list(objective.depends_on),
        "risk": objective.risk,
        "task_ids": list(objective.task_ids),
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


class ObjectiveLifecycle:
    """Persistence/idempotency adapter around one injected ObjectiveEngine.

    The adapter never creates or restores a second engine. A lifecycle
    checkpoint records the shared engine snapshot and the last committed
    operation. The checkpoint is appended before the operation marker so a
    restart between those writes can still recover the idempotency result.
    """

    def __init__(
        self,
        memory,
        *,
        engine: ObjectiveEngine,
        authorize: Callable[[str, str], bool] | None = None,
    ) -> None:
        if not isinstance(engine, ObjectiveEngine):
            raise TypeError("ObjectiveLifecycle requires the existing ObjectiveEngine instance.")
        self.memory = memory
        self.engine = engine
        self.authorize = authorize or (
            lambda operation, risk: operation == "register"
            or (operation in {"activate", "accept"} and risk in {"low", "normal"})
        )
        self._operations: dict[str, tuple[str, dict]] = {}
        self._replay()

    def _pages(self):
        cursor = 0
        while True:
            page = self.memory.events_page(after_seq=cursor, limit=1000)
            if not page:
                return
            yield from page
            cursor = page[-1]["seq"]
            if len(page) < 1000:
                return

    def _record_operation(self, operation_id: str, fingerprint: str, result: dict) -> None:
        previous = self._operations.get(operation_id)
        if previous and (previous[0] != fingerprint or _canonical(previous[1]) != _canonical(result)):
            raise ValueError("Operation id was replayed with conflicting content.")
        self._operations[operation_id] = (fingerprint, dict(result))

    def _replay(self) -> None:
        self.memory.verify()
        latest_checkpoint = None
        operation_events = []
        for event in self._pages():
            if event.get("kind") == "objective_lifecycle_checkpoint":
                latest_checkpoint = event.get("payload")
            elif event.get("kind") == "objective_lifecycle_operation":
                operation_events.append(event.get("payload"))

        if latest_checkpoint is not None:
            if latest_checkpoint.get("schema") != 1 or not isinstance(latest_checkpoint.get("snapshot"), list):
                raise ValueError("Objective lifecycle checkpoint is malformed.")
            # Restore into the single ObjectiveEngine supplied by UnifiedBrain.
            self.engine.restore_snapshot(latest_checkpoint["snapshot"])
            last_operation = latest_checkpoint.get("last_operation")
            if last_operation is not None:
                if not isinstance(last_operation, dict):
                    raise ValueError("Objective lifecycle checkpoint operation is malformed.")
                op_id = last_operation.get("operation_id")
                digest = last_operation.get("fingerprint")
                result = last_operation.get("result")
                if (not isinstance(op_id, str) or not op_id
                        or not isinstance(digest, str) or not isinstance(result, dict)):
                    raise ValueError("Objective lifecycle checkpoint operation identity is invalid.")
                self._record_operation(op_id, digest, result)

        for payload in operation_events:
            if not isinstance(payload, dict) or payload.get("schema") != 1:
                raise ValueError("Objective lifecycle operation journal is malformed.")
            op_id, digest = payload.get("operation_id"), payload.get("fingerprint")
            result = payload.get("result")
            if not isinstance(op_id, str) or not op_id or not isinstance(digest, str) or not isinstance(result, dict):
                raise ValueError("Objective lifecycle operation identity is invalid.")
            self._record_operation(op_id, digest, result)

        if operation_events and latest_checkpoint is None:
            raise ValueError("Lifecycle operations exist without a recovery checkpoint.")

    def _idempotent(self, operation_id: str, fingerprint: str):
        if not isinstance(operation_id, str) or not operation_id.strip() or len(operation_id) > 160:
            raise ValueError("A bounded operation_id is required.")
        prior = self._operations.get(operation_id)
        if prior:
            if prior[0] != fingerprint:
                raise ValueError("Idempotency key reused with different request content.")
            return dict(prior[1])
        return None

    def _commit(self, operation_id: str, fingerprint: str, result: dict) -> dict:
        last_operation = {
            "operation_id": operation_id,
            "fingerprint": fingerprint,
            "result": dict(result),
        }
        # Persist the resulting authoritative state first. If the operation
        # marker write is interrupted, replay recovers it from last_operation.
        self.memory.append("objective_lifecycle_checkpoint", {
            "schema": 1,
            "snapshot": list(self.engine.snapshot()),
            "last_operation": last_operation,
        })
        self.memory.append("objective_lifecycle_operation", {
            "schema": 1,
            **last_operation,
        })
        self._record_operation(operation_id, fingerprint, result)
        return dict(result)

    def register_many(self, objectives: Iterable[Objective], *, operation_id: str) -> dict:
        facts = tuple(objectives)
        if not facts or any(not isinstance(item, Objective) for item in facts):
            raise ValueError("At least one structured objective is required.")
        ids = [item.id for item in facts]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate objective IDs in registration batch.")
        fingerprints = [objective_fingerprint(item) for item in facts]
        request = {"action": "register_many", "objectives": fingerprints}
        fingerprint = hashlib.sha256(_canonical(request).encode("utf-8")).hexdigest()
        prior = self._idempotent(operation_id, fingerprint)
        if prior is not None:
            return prior

        for item in facts:
            if self.authorize("register", item.risk) is not True:
                raise PermissionError("Objective registration is not authorized.")

        existing = {item["id"]: item for item in self.engine.snapshot()}
        additions = []
        for item, item_fingerprint in zip(facts, fingerprints):
            current = existing.get(item.id)
            if current is None:
                additions.append(item)
                continue
            current_objective = self.engine.get(item.id).objective
            if objective_fingerprint(current_objective) != item_fingerprint:
                raise ValueError("Objective ID already exists with different definition.")

        if additions:
            self.engine.add_many(additions)
        snapshot = {item["id"]: item for item in self.engine.snapshot()}
        result = {
            "objective_ids": ids,
            "states": {key: snapshot[key]["state"] for key in ids},
        }
        return self._commit(operation_id, fingerprint, result)

    def register(self, objective: Objective, *, operation_id: str) -> dict:
        result = self.register_many((objective,), operation_id=operation_id)
        return {"objective_id": objective.id, "state": result["states"][objective.id]}

    def activate(self, objective_id: str, *, operation_id: str) -> dict:
        request = {"action": "activate", "objective_id": objective_id}
        fingerprint = hashlib.sha256(_canonical(request).encode("utf-8")).hexdigest()
        prior = self._idempotent(operation_id, fingerprint)
        if prior is not None:
            return prior
        record = self.engine.get(objective_id)
        if self.authorize("activate", record.objective.risk) is not True:
            raise PermissionError("Objective activation is not authorized by current policy.")
        if record.state is ObjectiveState.ACTIVE:
            result = {"objective_id": objective_id, "state": record.state.value}
        else:
            updated = self.engine.activate(objective_id)
            result = {"objective_id": objective_id, "state": updated.state.value}
        return self._commit(operation_id, fingerprint, result)

    def accept(
        self,
        objective_id: str,
        evidence: Iterable[EvidenceRecord],
        *,
        operation_id: str,
    ) -> dict:
        facts = tuple(evidence)
        evidence_data = [asdict(item) for item in facts]
        request = {"action": "accept", "objective_id": objective_id, "evidence": evidence_data}
        fingerprint = hashlib.sha256(_canonical(request).encode("utf-8")).hexdigest()
        prior = self._idempotent(operation_id, fingerprint)
        if prior is not None:
            return prior
        record = self.engine.get(objective_id)
        if self.authorize("accept", record.objective.risk) is not True:
            raise PermissionError("Objective acceptance is not authorized by current policy.")
        if record.state is ObjectiveState.ACCEPTED:
            if _canonical([asdict(item) for item in record.evidence]) != _canonical(evidence_data):
                raise ValueError("Accepted objective cannot be rewritten with different evidence.")
            result = {"objective_id": objective_id, "state": record.state.value}
        else:
            updated = self.engine.accept(objective_id, facts)
            result = {"objective_id": objective_id, "state": updated.state.value}
        return self._commit(operation_id, fingerprint, result)

    def snapshot(self) -> tuple[dict[str, object], ...]:
        return self.engine.snapshot()

    def status(self) -> dict:
        records = self.engine.snapshot()
        return {
            "objectives": list(records),
            "ready": [
                item["id"] for item in records
                if item["state"] in {"pending", "ready"}
                and all(
                    next((dep["state"] for dep in records if dep["id"] == dependency), None) == "accepted"
                    for dependency in item["depends_on"]
                )
            ],
            "accepted": sorted(item["id"] for item in records if item["state"] == "accepted"),
            "active": sorted(item["id"] for item in records if item["state"] == "active"),
            "operation_count": len(self._operations),
        }
