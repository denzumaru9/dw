"""Registry for specialist capabilities coordinated by the Unified Brain."""
from __future__ import annotations

from copy import deepcopy

from .contracts import CapabilityDescriptor


class CapabilityRegistry:
    """Stores validated capability descriptions; registration grants no execution authority."""

    def __init__(self) -> None:
        self._capabilities: dict[str, CapabilityDescriptor] = {}

    def register(self, capability: CapabilityDescriptor) -> None:
        if not isinstance(capability, CapabilityDescriptor):
            raise TypeError("Only CapabilityDescriptor instances can be registered.")
        if capability.name in self._capabilities:
            raise ValueError(f"Capability already registered: {capability.name}")
        self._capabilities[capability.name] = deepcopy(capability)

    def get(self, name: str) -> CapabilityDescriptor:
        try:
            return deepcopy(self._capabilities[name])
        except KeyError as exc:
            raise KeyError(f"Unknown capability: {name}") from exc

    def all(self) -> tuple[CapabilityDescriptor, ...]:
        return tuple(sorted((deepcopy(item) for item in self._capabilities.values()),
                            key=lambda item: item.name))

    def available(self, *, domain: str | None = None) -> tuple[CapabilityDescriptor, ...]:
        items = (deepcopy(capability) for capability in self._capabilities.values()
                 if capability.available and (domain is None or capability.domain == domain))
        return tuple(sorted(items, key=lambda item: item.name))

    def describe(self) -> tuple[dict[str, object], ...]:
        return tuple({
            "name": item.name, "domain": item.domain,
            "operations": list(item.operations), "version": item.version,
            "available": item.available,
        } for item in self.available())

    def __len__(self) -> int:
        return len(self._capabilities)
