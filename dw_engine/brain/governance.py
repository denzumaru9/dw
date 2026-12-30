"""Fail-closed authority and operation policy for Unified Brain."""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import FrozenSet
import os

# Unknown capability operations must never inherit permission by omission.
# Capability registration remains descriptive; each executable operation must
# be explicitly recognized here and still pass its target/risk/approval gates.
_KNOWN_OPERATIONS = frozenset({
    "read", "inspect", "discover", "plan", "validate", "review",
    "verify_history", "append_evidence", "discover_repository", "search_code", "search_public_information", "read_public_source", "read_public_repository", "read_public_file", "order_tasks", "analyze_problem", "analyze_problem_text",
    "assess_changes", "classify_failure", "evaluate_transition",
    "sum", "execute_objective", "transition", "reconcile_state",
    "create_checkpoint", "restore_checkpoint", "decide_next_objective",
    "activate_objective", "plan_objective_tasks", "accept_objective",
    "run_control_cycle", "verify_review_coverage", "register_task", "start_task", "complete_task", "fail_task", "retry_task", "cancel_task", "get_task", "remember_knowledge", "recall_knowledge", "recall_relevant_knowledge", "forget_knowledge", "prune_knowledge", "validate_media_input", "process_local_media_bytes", "get_local_health", "evaluate_release_gate",
    "inspect_codebase", "run_coding_validators", "extract_code", "assess_self_development", "diagnose_validation_failure", "structure_validation_feedback", "engineering_reasoning_protocol", "verify_algorithm", "analyze_python_architecture", "review_postgres_migration", "review_migration_directory", "retrieve_technical_knowledge", "retrieve_domain_knowledge", "classify_task_intent", "normalize_clarification_request", "prepare_engineering", "run_debug_experiment", "evaluate_capability_runs", "propose_learning_candidates",
    "train_model", "fine_tune_model", "train_transformer_lora_adapter", "fine_tune_transformer_lora_adapter", "register_transformer_adapter_version", "promote_transformer_adapter_version", "rollback_transformer_adapter_version", "get_active_transformer_adapter", "evaluate_model", "save_checkpoint", "resume_checkpoint", "register_model_version", "promote_model_version", "rollback_model_version", "get_training_status",
    "get_inference_status", "get_verified_learning_context", "prepare_pull_request_plan", "reply_to_message", "describe_self",
    "generate_natural_language", "generate_patch", "repair_patch", "synthesize_self_development",
    "write", "apply_patch", "run_task", "execute", "execute_task",
    "write_repository", "merge", "deploy", "paid_resource",
    "read_secret", "export_secret", "modify_worker",
    "write_worker_repository", "owner_override", "change_authority",
})
_EXTERNAL_WRITE_OPERATIONS = frozenset({
    "write", "apply_patch", "run_task", "execute", "execute_task",
    "write_repository",
})


@dataclass(frozen=True)
class AuthorityPolicy:
    """Immutable policy configuration; approvals are scoped config, not identity proof."""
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
        if not isinstance(self.repository_id, str) or not self.repository_id.strip():
            raise ValueError("A canonical repository identity is required.")
        if not isinstance(self.budget_limit, (int, float)) or isinstance(self.budget_limit, bool) or not math.isfinite(self.budget_limit):
            raise ValueError("Budget limit must be a finite number.")
        if self.budget_limit != 0 or self.allow_paid_resources:
            raise ValueError("DW project budget is fixed at zero; paid resources are prohibited.")
        if self.allow_secret_access:
            raise ValueError("Secret access is a non-overridable system boundary.")
        object.__setattr__(self, "owner_approvals", frozenset(self.owner_approvals))

    @classmethod
    def from_environment(cls, repository_id: str) -> "AuthorityPolicy":
        """Load narrowly owner-approved self-edit capability; fail closed."""
        from ..execution import dw_self_modification_paths
        approved = os.environ.get("DW_SELF_MODIFICATION_APPROVAL") == "OWNER_APPROVED"
        paths = dw_self_modification_paths() if approved else frozenset()
        key = f"write_worker_repository:{repository_id}"
        return cls(
            repository_id=repository_id,
            allow_worker_self_modification=bool(approved and paths),
            owner_approvals=frozenset({key}) if approved and paths else frozenset(),
        )

    def authorize(self, operation: str, *, target_repository: str | None = None,
                  target_paths: tuple[str, ...] | list[str] = (),
                  risk: str = "normal", estimated_cost: float = 0.0) -> tuple[bool, str]:
        if not isinstance(operation, str) or not operation.strip():
            return False, "Operation is required."
        operation = operation.strip().lower()
        if operation not in _KNOWN_OPERATIONS:
            return False, "Unknown operation is denied by the fail-closed policy."
        if not isinstance(risk, str) or risk not in {"low", "normal", "high", "critical"}:
            return False, "Unknown risk level."
        if isinstance(estimated_cost, bool) or not isinstance(estimated_cost, (int, float)):
            return False, "Estimated cost must be numeric."
        if not math.isfinite(estimated_cost) or estimated_cost < 0:
            return False, "Estimated cost must be finite and non-negative."
        if target_repository is not None and (not isinstance(target_repository, str) or not target_repository.strip()):
            return False, "Target repository must be a non-empty identifier."
        if estimated_cost > self.budget_limit or (estimated_cost > 0 and not self.allow_paid_resources):
            return False, "Budget policy denied this operation."
        if operation in {"read_secret", "export_secret"} and not self.allow_secret_access:
            return False, "Secret access is prohibited."
        approval_key = f"{operation}:{target_repository or '*'}"
        if operation == "merge" and (not self.allow_merge or approval_key not in self.owner_approvals):
            return False, "Merge requires policy enablement and operation-scoped owner approval."
        if operation == "deploy" and (not self.allow_deployment or approval_key not in self.owner_approvals):
            return False, "Deployment requires policy enablement and operation-scoped owner approval."
        if operation == "paid_resource" and not self.allow_paid_resources:
            return False, "Paid resources are prohibited."
        if operation in {"modify_worker", "write_worker_repository"}:
            if operation != "write_worker_repository" or not self.allow_worker_self_modification:
                return False, "Worker self-modification is prohibited."
            if not target_repository or target_repository.strip().lower() != self.repository_id.strip().lower():
                return False, "Self-modification must target the canonical DW repository."
            if not target_paths or not all(isinstance(path, str) and path.strip() for path in target_paths):
                return False, "Self-modification requires explicit target paths."
            from ..execution import dw_self_modification_paths
            approved_paths = dw_self_modification_paths()
            if not approved_paths or not frozenset(path.strip() for path in target_paths).issubset(approved_paths):
                return False, "Self-modification paths exceed the owner-configured allowlist."
            if f"write_worker_repository:{self.repository_id}" not in self.owner_approvals:
                return False, "Self-modification requires operation-scoped owner approval."
        if self.allowed_external_targets_only and operation in _EXTERNAL_WRITE_OPERATIONS and not target_repository:
            return False, "An explicit external repository target is required."
        if self.allowed_external_targets_only and target_repository:
            is_authorized_self_edit = (
                operation == "write_worker_repository"
                and self.allow_worker_self_modification
                and target_repository.strip().lower() == self.repository_id.strip().lower()
                and bool(target_paths)
                and f"write_worker_repository:{self.repository_id}" in self.owner_approvals
            )
            if target_repository.strip().lower() == self.repository_id.strip().lower() and not is_authorized_self_edit:
                return False, "DW cannot execute worker tasks against its own repository."
        if risk in {"high", "critical"}:
            return False, "High/critical-risk operations are blocked by worker policy."
        if operation in {"owner_override", "change_authority"} and approval_key not in self.owner_approvals:
            return False, "An operation-scoped owner approval is required."
        return True, "Allowed by current authority policy."


    def authorize_owner_task(self, *, owner_authenticated: bool, operation: str,
                             target_repository: str | None = None,
                             target_paths: tuple[str, ...] | list[str] = (),
                             risk: str = "normal", estimated_cost: float = 0.0) -> tuple[bool, str]:
        """Give verified Owner work scheduling precedence without bypassing policy.

        owner_authenticated must originate from the trusted Terminal identity adapter,
        never from request text, task metadata, or model output.
        """
        if owner_authenticated is not True:
            return False, "Owner priority requires a verified Owner identity."
        return self.authorize(
            operation, target_repository=target_repository, target_paths=target_paths,
            risk=risk, estimated_cost=estimated_cost,
        )
