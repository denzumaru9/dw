"""Dependency-aware deterministic task planner."""
"""Dependency-aware deterministic task planner with strict input contracts."""
from __future__ import annotations

import re

from .contracts import Task


class PlanningError(ValueError):
    """Raised when task definitions cannot be safely ordered."""


_TASK_ID = re.compile(r"[A-Za-z0-9_.-]{1,96}")


def plan_tasks(tasks: list[Task] | tuple[Task, ...],
               completed: set[str] | frozenset[str] | None = None) -> list[Task]:
    """Return a stable topological order without mutating caller-owned state.

    Completed IDs may refer to prerequisites satisfied by an earlier workflow,
    even when those tasks are not part of this batch. Every identifier is still
    validated so malformed values cannot accidentally satisfy a dependency.
    """
    if not isinstance(tasks, (list, tuple)):
        raise PlanningError("tasks must be a list or tuple of Task objects.")
    if completed is None:
        completed_ids: set[str] = set()
    elif isinstance(completed, (set, frozenset)):
        completed_ids = set(completed)
    else:
        raise PlanningError("completed must be a set or frozenset of task IDs.")
    if any(not isinstance(value, str) or _TASK_ID.fullmatch(value) is None
           for value in completed_ids):
        raise PlanningError("completed contains an invalid task identifier.")

    by_id: dict[str, Task] = {}
    for task in tasks:
        if not isinstance(task, Task):
            raise PlanningError("Every planned item must be a Task.")
        if not isinstance(task.depends_on, tuple) or any(
            not isinstance(value, str) or _TASK_ID.fullmatch(value) is None
            for value in task.depends_on
        ):
            raise PlanningError(f"Task {task.id} has invalid dependency identifiers.")
        if task.id in by_id:
            raise PlanningError("Task identifiers must be unique.")
        by_id[task.id] = task

    known = set(by_id) | completed_ids
    for task in tasks:
        missing = set(task.depends_on) - known
        if missing:
            raise PlanningError(f"Unknown dependencies for {task.id}: {sorted(missing)}")

    satisfied = set(completed_ids)
    pending = {key: value for key, value in by_id.items() if key not in satisfied}
    result: list[Task] = []
    while pending:
        ready = sorted(
            (task for task in pending.values()
             if set(task.depends_on) <= satisfied),
            key=lambda task: task.id,
        )
        if not ready:
            raise PlanningError("Dependency cycle detected.")
        for task in ready:
            result.append(task)
            satisfied.add(task.id)
            pending.pop(task.id)
    return result
