"""Idempotent objective lifecycle facade for the Unified Brain control plane.

This layer coordinates definitions and lifecycle persistence only. It does not
execute capabilities, schedule workers, or expand owner authority.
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
    """Durable, idempotent registration and lifecycle transitions.

    Each successful lifecycle mutation emits a bounded event and a full
    objective checkpoint. Duplicate operation IDs return the prior result only
    when their canonical request fingerprint matches; conflicting replays fail.
    """

    def __init__(
        self,
        memory,
        *,
        evidence_verifier: Callable[[EvidenceRecord], bool] | None = None,
        authorize: Callable[[str, str], bool] | None = None,
        objectives: Iterable[Objective] = (),
    ) -> None:
        self.memory = memory
        self.authorize = authorize or (lambda operation, risk: operation == "register" or (operation in {"activate", "accept"} and risk in {"low", "normal"}))
        self.engine = ObjectiveEngine((), evidence_verifier=evidence_verifier)
        self._operations: dict[str, tuple[str, dict]] = {}
        self._replay()
        for objective in objectives:
            self.register(objective, operation_id=f"bootstrap:{objective.id}")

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

    def _replay(self) -> None:
        self.memory.verify()
        latest_checkpoint = None
        events = []
        for event in self._pages():
            if event.get("kind") == "objective_lifecycle_checkpoint":
                latest_checkpoint = event.get("payload")
            elif event.get("kind") == "objective_lifecycle_operation":
                events.append(event.get("payload"))
        if latest_checkpoint is not None:
            if latest_checkpoint.get("schema") != 1 or not isinstance(latest_checkpoint.get("snapshot"), list):
                raise ValueError("Objective lifecycle checkpoint is malformed.")
            self.engine.restore_snapshot(latest_checkpoint["snapshot"])
        # Rebuild operation idempotency ledger from the append-only event stream.
        for payload in events:
            if not isinstance(payload, dict) or payload.get("schema") != 1:
                raise ValueError("Objective lifecycle operation journal is malformed.")
            op_id, digest = payload.get("operation_id"), payload.get("fingerprint")
            if not isinstance(op_id, str) or not op_id or not isinstance(digest, str):
                raise ValueError("Objective lifecycle operation identity is invalid.")
            result = payload.get("result")
            if not isinstance(result, dict):
                raise ValueError("Objective lifecycle operation result is invalid.")
            previous = self._operations.get(op_id)
            if previous and previous[0] != digest:
                raise ValueError("Operation id was replayed with conflicting content.")
            self._operations[op_id] = (digest, result)
        # Checkpoint is only a snapshot accelerator; event definitions and
        # transitions after it are reconciled by the canonical current snapshot.
        if events and latest_checkpoint is None:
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
        payload = {
            "schema": 1, "operation_id": operation_id,
            "fingerprint": fingerprint, "result": result,
        }
        self.memory.append("objective_lifecycle_operation", payload)
        self.memory.append("objective_lifecycle_checkpoint", {
            "schema": 1, "snapshot": list(self.engine.snapshot()),
            "last_operation_id": operation_id,
        })
        self._operations[operation_id] = (fingerprint, dict(result))
        return dict(result)

    def register(self, objective: Objective, *, operation_id: str) -> dict:
        request = {"action": "register", "objective": objective_fingerprint(objective)}
        fingerprint = hashlib.sha256(_canonical(request).encode()).hexdigest()
        prior = self._idempotent(operation_id, fingerprint)
        if prior is not None:
            return prior
        if self.authorize("register", objective.risk) is not True:
            raise PermissionError("Objective registration is not authorized.")
        existing_ids = {item["id"] for item in self.engine.snapshot()}
        if objective.id in existing_ids:
            existing = self.engine.get(objective.id).objective
            if objective_fingerprint(existing) != objective_fingerprint(objective):
                raise ValueError("Objective ID already exists with different definition.")
            result = {"objective_id": objective.id, "state": self.engine.get(objective.id).state.value}
            return self._commit(operation_id, fingerprint, result)
        self.engine.add(objective)
        result = {"objective_id": objective.id, "state": ObjectiveState.PENDING.value}
        return self._commit(operation_id, fingerprint, result)

    def activate(self, objective_id: str, *, operation_id: str) -> dict:
        request = {"action": "activate", "objective_id": objective_id}
        fingerprint = hashlib.sha256(_canonical(request).encode()).hexdigest()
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

    def accept(self, objective_id: str, evidence: Iterable[EvidenceRecord], *, operation_id: str) -> dict:
        facts = tuple(evidence)
        evidence_data = [asdict(item) for item in facts]
        request = {"action": "accept", "objective_id": objective_id, "evidence": evidence_data}
        fingerprint = hashlib.sha256(_canonical(request).encode()).hexdigest()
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
            "ready": [item["id"] for item in records if item["state"] in {"pending", "ready"}
                      and all(next((dep["state"] for dep in records if dep["id"] == dependency), None) == "accepted"
                              for dependency in item["depends_on"])],
            "accepted": sorted(item["id"] for item in records if item["state"] == "accepted"),
            "active": sorted(item["id"] for item in records if item["state"] == "active"),
            "operation_count": len(self._operations),
        }
