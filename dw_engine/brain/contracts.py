"""Contracts for DW's meta-control plane (not a reasoning engine)."""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class BrainStatus(str, Enum):
    IDLE = "idle"
    OBSERVING = "observing"
    PLANNING = "planning"
    READY = "ready"
    BLOCKED = "blocked"
    NEEDS_OWNER = "needs_owner"
    COMPLETE = "complete"


class DecisionAction(str, Enum):
    CONTINUE = "continue"
    BLOCK = "block"
    NEEDS_OWNER = "needs_owner"
    COMPLETE = "complete"


@dataclass(frozen=True)
class Objective:
    """A measurable mission objective presented to the control plane."""

    id: str
    title: str
    description: str = ""
    acceptance: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()
    risk: str = "normal"

    def __post_init__(self) -> None:
        if not self.id or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-"
            for char in self.id
        ):
            raise ValueError("Invalid objective id.")
        if not self.title.strip():
            raise ValueError("Objective title is required.")
        if self.risk not in {"low", "normal", "high", "critical"}:
            raise ValueError("Unknown objective risk.")
        if self.id in self.depends_on or len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("Invalid objective dependencies.")


@dataclass(frozen=True)
class CapabilityDescriptor:
    """Declarative capability metadata; registration grants no execution authority."""

    name: str
    domain: str
    operations: tuple[str, ...]
    version: str = "1"
    available: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Capability name is required.")
        if not self.domain or not self.domain.strip():
            raise ValueError("Capability domain is required.")
        if not self.operations or any(not item.strip() for item in self.operations):
            raise ValueError("At least one valid capability operation is required.")
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("Capability operations must be unique.")


@dataclass(frozen=True)
class BrainDecision:
    action: DecisionAction
    reason: str
    objective_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise ValueError("A brain decision requires an explanation.")
