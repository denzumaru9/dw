"""Validated contracts for DW's meta-control plane (not a reasoning engine)."""
from __future__ import annotations

import json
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


def _validate_json_object(value: dict[str, Any], label: str) -> None:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object.")
    try:
        encoded = json.dumps(value, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must contain finite JSON-compatible values.") from exc
    if len(encoded) > 16_384:
        raise ValueError(f"{label} exceeds the 16 KB limit.")


@dataclass(frozen=True)
class Objective:
    """A measurable mission objective presented to the control plane."""
    id: str
    title: str
    description: str = ""
    acceptance: tuple[str, ...] = ()
    depends_on: tuple[str, ...] = ()
    risk: str = "normal"
    task_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id or any(
            char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for char in self.id
        ):
            raise ValueError("Invalid objective id.")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValueError("Objective title is required.")
        if self.risk not in {"low", "normal", "high", "critical"}:
            raise ValueError("Unknown objective risk.")
        if not isinstance(self.acceptance, tuple) or any(not isinstance(x, str) or not x.strip() for x in self.acceptance):
            raise ValueError("Acceptance criteria must be non-empty strings.")
        if not isinstance(self.depends_on, tuple) or any(not isinstance(x, str) or not x for x in self.depends_on):
            raise ValueError("Objective dependencies must be valid identifiers.")
        if self.id in self.depends_on or len(set(self.depends_on)) != len(self.depends_on):
            raise ValueError("Invalid objective dependencies.")
        if not isinstance(self.task_ids, tuple) or any(
            not isinstance(x, str) or not x or any(char not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-" for char in x)
            for x in self.task_ids
        ) or len(set(self.task_ids)) != len(self.task_ids):
            raise ValueError("Objective task links must be unique valid task identifiers.")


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
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Capability name is required.")
        if not isinstance(self.domain, str) or not self.domain.strip():
            raise ValueError("Capability domain is required.")
        if not isinstance(self.operations, tuple) or not self.operations or any(
            not isinstance(item, str) or not item.strip() for item in self.operations
        ):
            raise ValueError("At least one valid capability operation is required.")
        if len(set(self.operations)) != len(self.operations):
            raise ValueError("Capability operations must be unique.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("Capability version is required.")
        if not isinstance(self.available, bool):
            raise ValueError("Capability availability must be boolean.")
        _validate_json_object(self.metadata, "Capability metadata")


@dataclass(frozen=True)
class BrainDecision:
    action: DecisionAction
    reason: str
    objective_id: str | None = None
    evidence: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.action, DecisionAction):
            raise ValueError("Decision action must be a DecisionAction.")
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("A brain decision requires an explanation.")
        _validate_json_object(self.evidence, "Decision evidence")


@dataclass(frozen=True)
class EvidenceRecord:
    """Evidence reference only; trust is established by an injected independent verifier."""
    criterion: str
    source: str
    sha256: str
    verifier: str
    passed: bool = True

    def __post_init__(self) -> None:
        import re
        if not isinstance(self.criterion, str) or not self.criterion.strip():
            raise ValueError("Evidence criterion is required.")
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("Evidence source is required.")
        if not isinstance(self.sha256, str) or re.fullmatch(r"[0-9a-f]{64}", self.sha256) is None:
            raise ValueError("Evidence requires a lowercase SHA-256 digest.")
        if not isinstance(self.verifier, str) or not self.verifier.strip():
            raise ValueError("Evidence verifier identity is required.")
        if self.passed is not True:
            raise ValueError("Failed evidence cannot satisfy objective acceptance.")
