"""Explicit specialist adapter orchestration with policy checks and evidence capture."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .governance import AuthorityPolicy
from .registry import CapabilityRegistry


@dataclass(frozen=True)
class CapabilityResult:
    capability: str
    operation: str
    success: bool
    output: Any = None
    reason: str = ""
    priority: int = 0


class CapabilityOrchestrator:
    """Only explicitly registered handlers can run; metadata alone never executes code."""
    def __init__(self, registry: CapabilityRegistry, policy: AuthorityPolicy) -> None:
        self.registry = registry
        self.policy = policy
        self._handlers: dict[tuple[str, str], Callable[..., Any]] = {}

    def health_report(self) -> tuple[dict[str, object], ...]:
        """Report local handler binding health, not remote service/process health."""
        report = []
        for descriptor in self.registry.all():
            bound = sorted(operation for operation in descriptor.operations
                           if (descriptor.name, operation) in self._handlers)
            unbound = sorted(set(descriptor.operations) - set(bound))
            report.append({
                "name": descriptor.name, "domain": descriptor.domain,
                "version": descriptor.version, "available": descriptor.available,
                "operations": list(descriptor.operations),
                "bound_operations": bound, "unbound_operations": unbound,
                "binding_status": (
                    "unavailable" if not descriptor.available
                    else "fully_bound" if not unbound
                    else "partially_bound"
                ),
                "healthy": bool(descriptor.available and not unbound),
            })
        return tuple(report)

    def bind(self, capability: str, operation: str, handler: Callable[..., Any]) -> None:
        descriptor = self.registry.get(capability)
        if operation not in descriptor.operations:
            raise ValueError("Operation is not declared by the capability.")
        if not callable(handler):
            raise TypeError("Capability handler must be callable.")
        key = (capability, operation)
        if key in self._handlers:
            raise ValueError("Capability handler is already bound.")
        self._handlers[key] = handler

    def invoke_owner_request(self, capability: str, operation: str, *,
                             owner_authenticated: bool = False, risk: str = "normal",
                             target_repository: str | None = None,
                             target_paths: tuple[str, ...] | list[str] = (),
                             estimated_cost: float = 0.0, **kwargs: Any) -> CapabilityResult:
        """Schedule verified Owner work at priority 100, without elevated privileges.

        Identity must be supplied by the trusted Terminal adapter. The capability
        must be registered, its operation declared, and a trusted handler bound.
        All existing risk, target, secret, and zero-budget policy gates still apply.
        """
        descriptor = self.registry.get(capability)
        if not descriptor.available:
            return CapabilityResult(capability, operation, False, reason="Capability unavailable.")
        if operation not in descriptor.operations:
            return CapabilityResult(capability, operation, False, reason="Undeclared operation.")
        allowed, reason = self.policy.authorize_owner_task(
            owner_authenticated=owner_authenticated, operation=operation,
            target_repository=target_repository, target_paths=target_paths,
            risk=risk, estimated_cost=estimated_cost,
        )
        if not allowed:
            return CapabilityResult(capability, operation, False, reason=reason)
        handler = self._handlers.get((capability, operation))
        if handler is None:
            return CapabilityResult(capability, operation, False,
                                    reason="No trusted handler is bound.")
        try:
            output = handler(**kwargs)
        except Exception as exc:
            return CapabilityResult(capability, operation, False,
                                    reason=f"Handler failed: {type(exc).__name__}: {str(exc)[:300]}")
        return CapabilityResult(
            capability, operation, True, output=output,
            reason="Completed as authenticated Owner-priority work.", priority=100,
        )

    def invoke(self, capability: str, operation: str, *, risk: str = "normal",
               target_repository: str | None = None, estimated_cost: float = 0.0,
               **kwargs: Any) -> CapabilityResult:
        descriptor = self.registry.get(capability)
        if not descriptor.available:
            return CapabilityResult(capability, operation, False, reason="Capability unavailable.")
        if operation not in descriptor.operations:
            return CapabilityResult(capability, operation, False, reason="Undeclared operation.")
        allowed, reason = self.policy.authorize(operation, target_repository=target_repository,
                                                risk=risk, estimated_cost=estimated_cost)
        if not allowed:
            return CapabilityResult(capability, operation, False, reason=reason)
        handler = self._handlers.get((capability, operation))
        if handler is None:
            return CapabilityResult(capability, operation, False, reason="No trusted handler is bound.")
        try:
            output = handler(**kwargs)
        except Exception as exc:
            return CapabilityResult(capability, operation, False,
                                    reason=f"Handler failed: {type(exc).__name__}: {str(exc)[:300]}")
        return CapabilityResult(capability, operation, True, output=output, reason="Completed.")
