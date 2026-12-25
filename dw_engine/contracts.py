"""Typed contracts shared by DW subsystems."""
from __future__ import annotations
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any
class TaskStatus(str, Enum):
    QUEUED="queued"; PLANNED="planned"; RUNNING="running"; VALIDATING="validating"; REVIEWING="reviewing"; ACCEPTED="accepted"; BLOCKED="blocked"; FAILED="failed"
@dataclass(frozen=True)
class Task:
    id: str
    title: str
    description: str = ""
    depends_on: tuple[str, ...] = ()
    allowed_paths: tuple[str, ...] = ()
    acceptance: tuple[str, ...] = ()
    risk: str = "normal"
    def __post_init__(self):
        if not self.id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for c in self.id): raise ValueError("Invalid task id.")
        if not self.title.strip(): raise ValueError("Task title is required.")
        if self.id in self.depends_on or len(set(self.depends_on)) != len(self.depends_on): raise ValueError("Invalid task dependencies.")
        if self.risk not in {"low","normal","high","critical"}: raise ValueError("Unknown task risk.")
@dataclass(frozen=True)
class ValidationResult:
    passed: bool
    checks: tuple[dict[str, Any], ...] = ()
    errors: tuple[str, ...] = ()
@dataclass(frozen=True)
class ReviewResult:
    complete: bool
    approved: bool
    reviewed_paths: tuple[str, ...] = ()
    findings: tuple[str, ...] = ()
    reason: str = ""
@dataclass
class RunRecord:
    run_id: str
    task_id: str
    status: TaskStatus
    created_at: str
    updated_at: str
    commit_sha: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)
    def to_dict(self):
        data=asdict(self); data["status"]=self.status.value; return data
