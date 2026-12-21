"""Fail-closed authority and operation policy for Unified Brain."""
from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


@dataclass(frozen=True)
class AuthorityPolicy:
    """Immutable hard boundaries; owner approvals are explicit, operation-scoped facts."""
    repository_id: str
    budget_limit: float = 0.0
    allowed_external_targets_only: bool = True
    allow_worker_self_modification: bool = False
    allow_merge: bool = False
    allow_deployment: bool = False
    allow_secret_access: bool = False
    allow_paid_resources: bool = False
    owner_approvals: FrozenSet[str] = frozenset()

    def __post_init__(self) -> None:
        if not self.repository_id.strip():
            raise ValueError("A canonical repository identity is required.")
        if self.budget_limit < 0:
            raise ValueError("Budget limit cannot be negative.")
        if self.budget_limit == 0 and self.allow_paid_resources:
            raise ValueError("Paid resources conflict with a zero budget.")

    def authorize(self, operation: str, *, target_repository: str | None = None,
                  risk: str = "normal", estimated_cost: float = 0.0) -> tuple[bool, str]:
        if not operation or not operation.strip():
            return False, "Operation is required."
        if risk not in {"low", "normal", "high", "critical"}:
            return False, "Unknown risk level."
        if estimated_cost < 0:
            return False, "Estimated cost cannot be negative."
        if estimated_cost > self.budget_limit or (estimated_cost > 0 and not self.allow_paid_resources):
            return False, "Budget policy denied this operation."
        if operation in {"read_secret", "export_secret"} and not self.allow_secret_access:
            return False, "Secret access is prohibited."
        if operation == "merge" and not self.allow_merge:
            return False, "Merge is not authorized by system policy."
        if operation == "deploy" and not self.allow_deployment:
            return False, "Deployment is not authorized by system policy."
        if operation == "paid_resource" and not self.allow_paid_resources:
            return False, "Paid resources are prohibited."
        if operation in {"modify_worker", "write_worker_repository"}:
            if not self.allow_worker_self_modification:
                return False, "Worker self-modification is prohibited."
        if self.allowed_external_targets_only and target_repository:
            if target_repository.strip().lower() == self.repository_id.strip().lower():
                return False, "DW cannot execute worker tasks against its own repository."
        if risk in {"high", "critical"}:
            return False, "High/critical-risk operations are blocked by worker policy."
        approval_key = f"{operation}:{target_repository or '*'}"
        if operation in {"owner_override", "change_authority"} and approval_key not in self.owner_approvals:
            return False, "An operation-scoped owner approval is required."
        return True, "Allowed by current authority policy."
