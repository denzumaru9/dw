"""Inspectable, evidence-bounded self-model for the DW runtime."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from .identity import get_identity


def build_self_model(runtime: Any, *, capabilities: tuple[dict[str, object], ...] | None = None) -> dict[str, Any]:
    """Describe DW's identity, architecture, available operations and known limits.

    This is introspection over software contracts and registered components. It
    deliberately makes no claim of subjective experience or consciousness.
    """
    identity = get_identity()
    if capabilities is None:
        capabilities = runtime.brain.capabilities
    native_operations = []
    model_assisted_operations = []
    for capability in capabilities:
        target = model_assisted_operations if capability["name"] in {
            "conversation", "provider_inference"
        } else native_operations
        target.append({
            "capability": capability["name"],
            "operations": list(capability["operations"]),
            "domain": capability["domain"],
        })
    return {
        "schema_version": 1,
        "identity": {
            "id": identity["id"],
            "name": identity["name"],
            "full_name": identity["full_name"],
            "kind": identity["kind"],
            "purpose": identity["purpose"],
            "parent_system": identity["parent_system"],
            "relationship": deepcopy(identity["relationship"]),
        },
        "architecture": {
            "runtime": "DW Runtime",
            "coordinator": "Unified Brain",
            "memory": "append-only engineering journal and owner-consented knowledge store",
            "task_state": "durable task ledger",
            "inference_policy": "local-only; no implicit hosted-provider fallback",
        },
        "capabilities": {
            "dw_native": native_operations,
            "model_assisted": model_assisted_operations,
        },
        "authority_boundaries": deepcopy(identity["authority"]),
        "known_limits": [
            "Natural-language analysis is bounded by implemented extraction and planning algorithms.",
            "Open-ended language generation and flexible dialogue are model-assisted, not DW-native.",
            "A registered capability does not prove that its operation is available or successful in every runtime.",
            "Self-description is generated from software contracts; it is not evidence of subjective experience.",
        ],
        "awareness_statement": (
            "DW can inspect and report its declared identity, registered capabilities, "
            "authority boundaries, and known limitations. This is operational self-modeling, "
            "not a claim of human-like consciousness or subjective experience."
        ),
    }
