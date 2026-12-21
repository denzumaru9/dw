"""Mission/objective lifecycle and deterministic dependency resolution."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from .contracts import Objective


class ObjectiveState(str, Enum):
    PENDING = "pending"
    READY = "ready"
    ACTIVE = "active"
    BLOCKED = "blocked"
    ACCEPTED = "accepted"


@dataclass(frozen=True)
class ObjectiveRecord:
    objective: Objective
    state: ObjectiveState = ObjectiveState.PENDING
    evidence: tuple[str, ...] = ()


class ObjectiveEngine:
    def __init__(self, objectives: Iterable[Objective] = ()) -> None:
        self._records: dict[str, ObjectiveRecord] = {}
        for objective in objectives:
            self.add(objective)
        self._validate_graph()

    def add(self, objective: Objective) -> None:
        self.add_many((objective,))

    def add_many(self, objectives: Iterable[Objective]) -> None:
        additions = tuple(objectives)
        candidate = dict(self._records)
        for objective in additions:
            if objective.id in candidate:
                raise ValueError(f"Duplicate objective: {objective.id}")
            candidate[objective.id] = ObjectiveRecord(objective)
        previous = self._records
        self._records = candidate
        try:
            self._validate_graph()
        except Exception:
            self._records = previous
            raise

    def _validate_graph(self) -> None:
        for record in self._records.values():
            missing = set(record.objective.depends_on) - self._records.keys()
            if missing:
                raise ValueError(f"Unknown objective dependencies for {record.objective.id}: {sorted(missing)}")
        visiting: set[str] = set()
        visited: set[str] = set()
        def visit(key: str) -> None:
            if key in visiting:
                raise ValueError("Objective dependency cycle detected.")
            if key in visited:
                return
            visiting.add(key)
            for dependency in sorted(self._records[key].objective.depends_on):
                visit(dependency)
            visiting.remove(key)
            visited.add(key)
        for key in sorted(self._records):
            visit(key)

    def get(self, objective_id: str) -> ObjectiveRecord:
        try:
            return self._records[objective_id]
        except KeyError as exc:
            raise KeyError(f"Unknown objective: {objective_id}") from exc

    def ready(self) -> tuple[ObjectiveRecord, ...]:
        return tuple(self._records[key] for key in sorted(self._records)
                     if self._records[key].state in {ObjectiveState.PENDING, ObjectiveState.READY}
                     and all(self._records[item].state is ObjectiveState.ACCEPTED
                             for item in self._records[key].objective.depends_on))

    def activate(self, objective_id: str) -> ObjectiveRecord:
        record = self._records[objective_id]
        if record not in self.ready():
            raise ValueError("Objective dependencies are not accepted.")
        updated = ObjectiveRecord(record.objective, ObjectiveState.ACTIVE, record.evidence)
        self._records[objective_id] = updated
        return updated

    def accept(self, objective_id: str, evidence: Iterable[str]) -> ObjectiveRecord:
        record = self._records[objective_id]
        if record.state is not ObjectiveState.ACTIVE:
            raise ValueError("Only an active objective can be accepted.")
        facts = tuple(item.strip() for item in evidence if isinstance(item, str) and item.strip())
        required = record.objective.acceptance
        if not facts or (required and not set(required).issubset(set(facts))):
            raise ValueError("Acceptance evidence is missing or incomplete.")
        if not all(self._records[item].state is ObjectiveState.ACCEPTED
                   for item in record.objective.depends_on):
            raise ValueError("Objective dependencies are not accepted.")
        updated = ObjectiveRecord(record.objective, ObjectiveState.ACCEPTED, facts)
        self._records[objective_id] = updated
        return updated

    def snapshot(self) -> tuple[dict[str, object], ...]:
        return tuple({
            "id": item.objective.id, "title": item.objective.title,
            "description": item.objective.description,
            "acceptance": list(item.objective.acceptance),
            "depends_on": list(item.objective.depends_on),
            "risk": item.objective.risk, "state": item.state.value,
            "evidence": list(item.evidence),
        } for item in (self._records[key] for key in sorted(self._records)))

    def restore_snapshot(self, snapshot: Iterable[dict[str, object]]) -> None:
        """Atomically restore validated objective definitions and lifecycle evidence."""
        restored: dict[str, ObjectiveRecord] = {}
        for item in snapshot:
            if not isinstance(item, dict):
                raise ValueError("Objective checkpoint entry must be an object.")
            objective = Objective(
                id=item.get("id"), title=item.get("title"),
                description=item.get("description", ""),
                acceptance=tuple(item.get("acceptance", ())),
                depends_on=tuple(item.get("depends_on", ())),
                risk=item.get("risk", "normal"),
            )
            if objective.id in restored:
                raise ValueError(f"Duplicate objective in checkpoint: {objective.id}")
            try:
                state = ObjectiveState(item.get("state", ObjectiveState.PENDING.value))
            except ValueError as exc:
                raise ValueError("Unknown objective checkpoint state.") from exc
            evidence = item.get("evidence", [])
            if not isinstance(evidence, (list, tuple)) or any(not isinstance(x, str) for x in evidence):
                raise ValueError("Objective checkpoint evidence is invalid.")
            restored[objective.id] = ObjectiveRecord(objective, state, tuple(evidence))
        previous = self._records
        self._records = restored
        try:
            self._validate_graph()
            for record in self._records.values():
                if record.state is ObjectiveState.ACCEPTED:
                    if not record.evidence:
                        raise ValueError("Accepted objective checkpoint is missing evidence.")
                    if not all(self._records[key].state is ObjectiveState.ACCEPTED
                               for key in record.objective.depends_on):
                        raise ValueError("Accepted objective checkpoint has unaccepted dependencies.")
        except Exception:
            self._records = previous
            raise
