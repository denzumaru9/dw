"""Deterministic goal graph and control-plane state transitions.

This module plans and records work only. It does not execute tools, grant
permissions, or authorize repository/infrastructure changes.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class GoalStatus(str, Enum):
    QUEUED = "queued"
    PLANNED = "planned"
    RUNNING = "running"
    NEEDS_INPUT = "needs_input"
    BLOCKED = "blocked"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


_TERMINAL = {GoalStatus.NEEDS_INPUT, GoalStatus.BLOCKED, GoalStatus.COMPLETED, GoalStatus.CANCELLED}
_ALLOWED = {
    GoalStatus.QUEUED: {GoalStatus.PLANNED, GoalStatus.BLOCKED, GoalStatus.CANCELLED},
    GoalStatus.PLANNED: {GoalStatus.RUNNING, GoalStatus.BLOCKED, GoalStatus.NEEDS_INPUT, GoalStatus.CANCELLED},
    GoalStatus.RUNNING: {GoalStatus.COMPLETED, GoalStatus.BLOCKED, GoalStatus.NEEDS_INPUT, GoalStatus.CANCELLED},
    GoalStatus.NEEDS_INPUT: {GoalStatus.PLANNED, GoalStatus.CANCELLED},
    GoalStatus.BLOCKED: {GoalStatus.PLANNED, GoalStatus.CANCELLED},
    GoalStatus.COMPLETED: set(),
    GoalStatus.CANCELLED: set(),
}


@dataclass(frozen=True)
class GoalTask:
    id: str
    title: str
    capability: str
    depends_on: tuple[str, ...] = ()
    risk: str = "normal"
    owner_approval_required: bool = False

    def __post_init__(self) -> None:
        if not self.id or len(self.id) > 96 or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.:-"
            for char in self.id
        ):
            raise ValueError("Invalid goal task id.")
        if not self.title.strip() or len(self.title) > 240:
            raise ValueError("Goal task title must contain 1..240 characters.")
        if not self.capability.strip() or len(self.capability) > 96:
            raise ValueError("A bounded capability name is required.")
        if self.risk not in {"low", "normal", "high", "critical"}:
            raise ValueError("Unknown goal task risk.")
        if self.id in self.depends_on or len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("Goal task dependencies must be unique and cannot reference itself.")


@dataclass(frozen=True)
class GoalTransition:
    task_id: str
    previous: GoalStatus
    current: GoalStatus
    reason: str
    evidence_ref: str | None = None


class GoalGraph:
    """Validate and order a bounded dependency graph deterministically."""

    def __init__(self, tasks: Iterable[GoalTask], *, max_tasks: int = 200):
        values = tuple(tasks)
        if not values or len(values) > max_tasks:
            raise ValueError(f"Goal graph must contain 1..{max_tasks} tasks.")
        ids = [task.id for task in values]
        if len(ids) != len(set(ids)):
            raise ValueError("Goal task ids must be unique.")
        self.tasks = {task.id: task for task in values}
        for task in values:
            missing = set(task.depends_on) - self.tasks.keys()
            if missing:
                raise ValueError(f"Unknown dependencies for {task.id}: {sorted(missing)}")
        self.order = self._topological_order()

    def _topological_order(self) -> tuple[str, ...]:
        remaining = {key: set(task.depends_on) for key, task in self.tasks.items()}
        ordered: list[str] = []
        while remaining:
            ready = sorted(key for key, deps in remaining.items() if not deps)
            if not ready:
                raise ValueError("Goal graph contains a dependency cycle.")
            for key in ready:
                ordered.append(key)
                remaining.pop(key)
            for deps in remaining.values():
                deps.difference_update(ready)
        return tuple(ordered)

    def ready(self, statuses: dict[str, GoalStatus]) -> tuple[GoalTask, ...]:
        result = []
        for task_id in self.order:
            task = self.tasks[task_id]
            if statuses.get(task_id, GoalStatus.QUEUED) not in {GoalStatus.QUEUED, GoalStatus.PLANNED}:
                continue
            if all(statuses.get(dep) == GoalStatus.COMPLETED for dep in task.depends_on):
                result.append(task)
        return tuple(result)


class GoalCoordinator:
    """Journal state transitions; execution remains behind separate policy gates."""

    def __init__(self, memory, graph: GoalGraph):
        self.memory = memory
        self.graph = graph
        self.statuses = {task_id: GoalStatus.QUEUED for task_id in graph.order}
        self.transitions: list[GoalTransition] = []

    def transition(
        self,
        task_id: str,
        target: GoalStatus | str,
        *,
        reason: str,
        evidence_ref: str | None = None,
        owner_approved: bool = False,
    ) -> GoalTransition:
        if task_id not in self.graph.tasks:
            raise KeyError("Unknown goal task.")
        target = GoalStatus(target)
        task = self.graph.tasks[task_id]
        current = self.statuses[task_id]
        if target not in _ALLOWED[current]:
            raise ValueError(f"Illegal goal transition: {current.value} -> {target.value}.")
        if not reason.strip() or len(reason) > 500:
            raise ValueError("A bounded transition reason is required.")
        if target == GoalStatus.RUNNING:
            if task.risk in {"high", "critical"} or task.owner_approval_required:
                if not owner_approved:
                    raise PermissionError("This task requires explicit owner approval before execution.")
            if not all(self.statuses.get(dep) == GoalStatus.COMPLETED for dep in task.depends_on):
                raise PermissionError("Goal dependencies are not complete.")
        if target == GoalStatus.COMPLETED and not evidence_ref:
            raise ValueError("Completion requires an evidence reference.")
        if evidence_ref is not None and (len(evidence_ref) > 300 or "\n" in evidence_ref):
            raise ValueError("Evidence reference must be a bounded single line.")
        transition = GoalTransition(task_id, current, target, reason.strip(), evidence_ref)
        self.memory.append("goal_state_transition", {
            "task_id": task_id,
            "from": current.value,
            "to": target.value,
            "reason": reason.strip(),
            "evidence_ref": evidence_ref,
            "risk": task.risk,
        })
        self.statuses[task_id] = target
        self.transitions.append(transition)
        return transition

    def snapshot(self) -> dict:
        return {
            "order": list(self.graph.order),
            "statuses": {key: value.value for key, value in self.statuses.items()},
            "ready": [task.id for task in self.graph.ready(self.statuses)],
            "terminal": sorted(key for key, value in self.statuses.items() if value in _TERMINAL),
        }
