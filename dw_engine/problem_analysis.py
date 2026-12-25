"""Deterministic analysis for explicitly structured problem requirements.

This module does not infer requirements from free-form language. A caller must
supply requirement boundaries and declared conflicts; DW validates, orders,
and explains those inputs without asking a language model to decide them.
"""
from __future__ import annotations

from dataclasses import dataclass

from .contracts import Task
from .planning import PlanningError, plan_tasks


@dataclass(frozen=True)
class ProblemRequirement:
    id: str
    title: str
    description: str = ""
    depends_on: tuple[str, ...] = ()
    acceptance: tuple[str, ...] = ()
    conflicts_with: tuple[str, ...] = ()
    risk: str = "normal"


@dataclass(frozen=True)
class ProblemConflict:
    left: str
    right: str
    reason: str


@dataclass(frozen=True)
class PlanningDecision:
    requirement_id: str
    reason: str


@dataclass(frozen=True)
class ProblemAnalysis:
    tasks: tuple[Task, ...]
    ordered_task_ids: tuple[str, ...]
    conflicts: tuple[ProblemConflict, ...]
    decisions: tuple[PlanningDecision, ...]

    @property
    def ready(self) -> bool:
        """True only when no explicitly declared requirement conflict exists."""
        return not self.conflicts


def analyze_problem(requirements: list[ProblemRequirement] | tuple[ProblemRequirement, ...],
                    *, completed: set[str] | None = None) -> ProblemAnalysis:
    """Validate structured requirements and produce an explainable task order.

    Conflict detection is deliberately limited to relationships explicitly
    declared by the caller. It does not claim semantic contradiction detection
    over arbitrary natural-language descriptions.
    """
    items = tuple(requirements)
    by_id = {item.id: item for item in items}
    if len(by_id) != len(items):
        raise ValueError("Requirement identifiers must be unique.")

    conflicts: set[tuple[str, str]] = set()
    for item in items:
        if item.id in item.conflicts_with:
            raise ValueError(f"Requirement {item.id} cannot conflict with itself.")
        unknown = set(item.conflicts_with) - set(by_id)
        if unknown:
            raise ValueError(
                f"Unknown conflict targets for {item.id}: {sorted(unknown)}"
            )
        for other in item.conflicts_with:
            conflicts.add(tuple(sorted((item.id, other))))

    tasks = tuple(
        Task(
            id=item.id,
            title=item.title,
            description=item.description,
            depends_on=item.depends_on,
            acceptance=item.acceptance,
            risk=item.risk,
        )
        for item in items
    )
    order = tuple(task.id for task in plan_tasks(tasks, completed=completed))

    conflict_records = tuple(
        ProblemConflict(
            left=left,
            right=right,
            reason=f"{left} and {right} are explicitly declared incompatible.",
        )
        for left, right in sorted(conflicts)
    )

    completed_ids = set(completed or ())
    decisions = []
    for task_id in order:
        task = by_id[task_id]
        prerequisites = sorted(set(task.depends_on) - completed_ids)
        if prerequisites:
            reason = "Scheduled after declared prerequisites: " + ", ".join(prerequisites) + "."
        else:
            reason = "No outstanding declared prerequisites; deterministic ID ordering applies."
        decisions.append(PlanningDecision(task_id, reason))
        completed_ids.add(task_id)

    return ProblemAnalysis(
        tasks=tasks,
        ordered_task_ids=order,
        conflicts=conflict_records,
        decisions=tuple(decisions),
    )
