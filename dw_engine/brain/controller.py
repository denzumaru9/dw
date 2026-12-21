"""Unified Brain control plane coordinating existing DW specialist modules."""
from __future__ import annotations

from typing import Iterable

from ..autonomy import GateEvidence
from ..contracts import Task
from ..runtime import Runtime
from .contracts import BrainDecision, BrainStatus, CapabilityDescriptor, DecisionAction
from .registry import CapabilityRegistry


class UnifiedBrain:
    """Meta-controller over Runtime; reasoning and execution stay in specialist adapters.

    This first slice deliberately coordinates existing deterministic capabilities rather
    than introducing a second LLM/reasoning implementation.
    """

    def __init__(self, runtime: Runtime, registry: CapabilityRegistry | None = None) -> None:
        self.runtime = runtime
        self.registry = registry or self._default_registry()
        self.status = BrainStatus.IDLE
        self._last_observation: dict | None = None

    @staticmethod
    def _default_registry() -> CapabilityRegistry:
        registry = CapabilityRegistry()
        capabilities = (
            CapabilityDescriptor("repository_intelligence", "awareness", ("discover_repository",)),
            CapabilityDescriptor("task_planning", "strategy", ("order_tasks",)),
            CapabilityDescriptor("quality_assurance", "assurance", ("assess_changes",)),
            CapabilityDescriptor("recovery_policy", "continuity", ("classify_failure",)),
            CapabilityDescriptor("engineering_memory", "continuity", ("append_evidence", "verify_history")),
            CapabilityDescriptor("autonomy_governance", "governance", ("evaluate_transition",)),
        )
        for capability in capabilities:
            registry.register(capability)
        return registry

    @property
    def capabilities(self) -> tuple[dict[str, object], ...]:
        return self.registry.describe()

    def observe(self) -> dict:
        """Reconcile repository facts and memory integrity into one observation."""
        self.status = BrainStatus.OBSERVING
        discovered = self.runtime.discover()
        memory_events = self.runtime.memory.verify()
        observation = {
            "inventory_files": len(discovered["inventory"].files),
            "languages": dict(discovered["inventory"].languages),
            "toolchains": discovered["toolchains"],
            "graph_nodes": len(discovered["graph"]["nodes"]),
            "graph_edges": len(discovered["graph"]["edges"]),
            "graph_truncated": bool(discovered["graph"]["truncated"]),
            "memory_events": memory_events,
        }
        self.runtime.memory.append("unified_brain_observation", observation)
        self._last_observation = observation
        self.status = BrainStatus.READY
        return dict(observation)

    def plan(self, tasks: Iterable[Task], completed: set[str] | None = None) -> tuple[Task, ...]:
        """Delegate dependency ordering to the existing deterministic planner."""
        self.status = BrainStatus.PLANNING
        ordered = tuple(self.runtime.plan(list(tasks), completed))
        self.runtime.memory.append(
            "unified_brain_plan",
            {"task_ids": [task.id for task in ordered], "status": "planned"},
        )
        self.status = BrainStatus.READY if ordered else BrainStatus.COMPLETE
        return ordered

    def assess(self, changed_paths: list[str]) -> dict:
        """Delegate deterministic quality assessment; this is not final acceptance."""
        result = self.runtime.quality(changed_paths)
        action = DecisionAction.CONTINUE if result.get("passed") else DecisionAction.BLOCK
        self.runtime.memory.append(
            "unified_brain_assessment",
            {"action": action.value, "changed_paths": sorted(set(changed_paths)),
             "passed": bool(result.get("passed"))},
        )
        if action is DecisionAction.BLOCK:
            self.status = BrainStatus.BLOCKED
        return result

    def recover(
        self, *, failure_kind: str, attempts: int, risk: str,
        validation_failed: bool = False,
    ) -> BrainDecision:
        """Ask the existing bounded recovery policy; never bypass its decision."""
        result = self.runtime.recover(
            failure_kind=failure_kind,
            attempts=attempts,
            risk=risk,
            validation_failed=validation_failed,
        )
        action = DecisionAction.CONTINUE if result["retry_allowed"] else DecisionAction.BLOCK
        decision = BrainDecision(
            action=action,
            reason=str(result["reason"]),
            evidence={"failure_kind": failure_kind, "attempts": attempts, "risk": risk},
        )
        self.runtime.memory.append(
            "unified_brain_recovery_decision",
            {"action": decision.action.value, "reason": decision.reason,
             "evidence": decision.evidence},
        )
        if action is DecisionAction.BLOCK:
            self.status = BrainStatus.BLOCKED
        return decision

    def transition(self, state: str, evidence: GateEvidence, *, risk: str = "normal") -> str:
        """Delegate lifecycle authorization to the existing fail-closed state machine."""
        next_value = self.runtime.transition(state, evidence, risk=risk)
        self.runtime.memory.append(
            "unified_brain_control_transition",
            {"from": state, "to": next_value, "risk": risk},
        )
        if next_value == "blocked":
            self.status = BrainStatus.BLOCKED
        return next_value
