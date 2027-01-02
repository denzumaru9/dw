"""Repository-wide component inventory and behavioral integration audit.

The catalog is an architecture map, not proof of execution. This audit also
enumerates repository source files and reports files that have no owner domain.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import subprocess
from typing import Iterable

from .repository_audit import audit_complete_repository


@dataclass(frozen=True)
class ComponentSpec:
    name: str
    domain: str
    modules: tuple[str, ...]
    activation: str
    brain_capability: str | None = None
    description: str = ""
    optional: bool = False


COMPONENTS = (
    ComponentSpec("control_plane", "governance", ("dw_engine/brain/__init__.py", "dw_engine/brain/contracts.py", "dw_engine/brain/controller.py", "dw_engine/brain/self_development.py", "dw_engine/brain/orchestration.py", "dw_engine/brain/registry.py", "dw_engine/brain/governance.py", "dw_engine/brain/objectives.py", "dw_engine/brain/state.py", "deterministic_worker.py"), "runtime", "control_cycle", "Unified Brain policy and coordination."),
    ComponentSpec("runtime_composition", "runtime", ("dw_engine/__init__.py", "dw_engine/runtime.py", "dw_engine/workflow.py", "dw_engine/cli.py", "dw_engine/__main__.py", "dw_engine/pipeline.py", "dw_engine/integration.py", "dw_engine/repository_audit.py"), "runtime", None, "Composition root and operator entry points."),
    ComponentSpec("conversation_sessions", "communication", ("dw_engine/conversation.py", "dw_engine/response_quality.py"), "runtime", "conversation", "Brain-mediated multi-turn sessions with durable mailbox history, bounded knowledge, and output-quality guards."),
    ComponentSpec("repository_intelligence", "understanding", ("dw_engine/repository.py", "dw_engine/graph.py", "dw_engine/search.py", "dw_engine/impact.py", "dw_context_engine.py"), "runtime", "repository_intelligence", "Inventory, graph, search, reverse-dependency impact analysis and context."),
    ComponentSpec("internet_research", "networking", ("dw_engine/networking.py", "dw_engine/research_agent.py", "dw_engine/research_verifier.py", "scripts/dw_research_live_acceptance.py"), "conditional_runtime", "internet_research", "DW-owned research planning, iterative evidence collection and source comparison over an authenticated public-search transport.", optional=True),
    ComponentSpec("instruction_and_planning", "planning", ("dw_engine/goals.py", "dw_engine/planning.py", "dw_engine/problem_analysis.py", "dw_engine/contracts.py", "roadmap_dispatcher.py"), "runtime", "task_planning", "Task contracts, structured planning and conservative natural-language relation extraction."),
    ComponentSpec("native_engineering", "engineering", ("dw_engine/native_engine.py", "dw_engine/native_pipeline.py", "dw_engine/native_sandbox.py", "dw_engine/native_experiments.py", "scripts/dw_native_benchmark.py", "dw_engine/native_patch.py", "dw_engine/native_patch_impact.py", "dw_engine/native_patch_review.py", "dw_engine/native_patch_validation.py", "dw_engine/native_learning.py"), "runtime", "native_engineering", "Brain-routed typed-IR proposals, sandboxed debugging experiments, patch review and evidence-bound benchmark execution."),
    ComponentSpec("native_training", "model_training", ("dw_training/__init__.py", "dw_training/model.py", "dw_training/trainer.py", "dw_training/checkpoint.py", "dw_training/registry.py", "dw_training/service.py", "dw_training/transformer_lora.py", "dw_training/adapter_registry.py"), "runtime", "native_training", "Local statistical-model training plus optional offline PEFT LoRA adapter training, held-out evaluation, integrity-checked checkpoints, and explicit version promotion/rollback."),
    ComponentSpec("provider_inference", "inference", ("llm_provider.py", "inferway_provider.py", "gemini_runner.py", "dw_engine/inference.py"), "explicit_provider", "provider_inference", "DW inference boundary and local loopback adapter; provider selection remains separately gated."),
    ComponentSpec("coding_engine", "engineering", ("local_coding_engine.py", "dw_engine/code_extraction.py"), "runtime", "coding_engine", "Offline repository indexing, static source analysis, fixed validators, and safe code extraction."),
    ComponentSpec("mechanical_engineering", "engineering", ("dw_engine/mechanical_calculations.py",), "runtime", "mechanical_engineering", "Deterministic SI-unit educational calculations; not certified engineering design."),
    ComponentSpec("historical_market_analysis", "analytics", ("dw_engine/market_analysis.py",), "runtime", "historical_market_analysis", "Read-only historical price-series statistics; no trading, exchange access, or investment advice."),
    ComponentSpec("reasoning_engine", "reasoning", ("dw_engine/reasoning.py",), "runtime", "reasoning_engine", "Evidence-first diagnosis and structured engineering reasoning."),
    ComponentSpec("algorithm_verification", "assurance", ("dw_engine/algorithm_verification.py",), "runtime", "algorithm_verification", "Bounded differential/property verification for trusted callable pairs; not sandboxed."),
    ComponentSpec("architecture_analysis", "understanding", ("dw_engine/architecture_analysis.py",), "runtime", "architecture_analysis", "Static import graph, cycle and layer-boundary analysis."),
    ComponentSpec("sql_migration_review", "assurance", ("dw_engine/sql_migration_review.py",), "runtime", "sql_migration_review", "Read-only heuristic SQL migration risk review."),
    ComponentSpec("knowledge_retrieval", "continuity", ("dw_engine/knowledge_retrieval.py", "dw_engine/semantic_embeddings.py", "dw_engine/domain_knowledge.py", "dw_engine/knowledge_paths.py"), "runtime", "knowledge_retrieval", "Curated technical and owner-approved local knowledge retrieval with optional cache-only neural reranking."),
    ComponentSpec("request_understanding", "planning", ("dw_engine/intent.py", "dw_engine/clarification.py", "dw_engine/clarification_cli.py"), "runtime", "request_understanding", "Intent classification and structured clarification contracts."),
    ComponentSpec("execution_and_toolchains", "execution", ("dw_engine/execution.py", "dw_engine/worker.py", "dw_engine/runner.py", "dw_engine/toolchains.py", "dw_engine/paths.py", "dw_engine/patches.py", "dw_engine/safe_bootstrap.py"), "explicit_authorization", None, "Confined patch execution and isolated external worktrees."),
    ComponentSpec("validation_and_assurance", "assurance", ("dw_engine/validation.py", "dw_engine/quality.py", "dw_engine/review.py", "dw_engine/review_chunks.py", "dw_engine/language_validation.py", "dw_engine/self_coding_acceptance.py", "independent_reviewer.py"), "runtime", "quality_assurance", "Validation, quality and review coverage."),
    ComponentSpec("memory_and_knowledge", "continuity", ("dw_engine/memory.py", "dw_engine/knowledge.py", "dw_engine/knowledge_crypto.py", "dw_engine/knowledge_key.py", "dw_engine/knowledge_backup.py", "dw_engine/task_ledger.py", "dw_engine/memory_outbox.py", "dw_engine/memory_sync.py", "dw_engine/memory_sync_client.py", "dw_engine/memory_sync_contracts.py", "dw_engine/memory_merge.py", "dw_engine/workflow_memory.py", "dw_engine/verified_learning_sync.py", "engineering_memory.py"), "runtime_and_explicit_sync", "engineering_memory", "Journal, ledger, knowledge storage and opt-in sync."),
    ComponentSpec("recovery_and_evolution", "continuity", ("dw_engine/recovery.py", "dw_engine/context_recovery.py", "recovery_agent.py", "dw_engine/autonomy.py", "dw_engine/evolution.py"), "runtime", "recovery_policy", "Bounded recovery, durable context checkpoints, and evidence-gated evolution."),
    ComponentSpec("github_coordination", "integration", ("dw_engine/github.py", "dw_engine/github_cli.py", "dw_engine/github_memory.py", "dw_engine/github_public.py"), "explicit_github_action", "github_coordination", "PR planning and GitHub adapter."),
    ComponentSpec("terminal_and_android", "transport", ("dw_engine/terminal.py", "dw_engine/terminal_runner.py", "dw_engine/terminal_coding.py", "dw_engine/terminal_tools.py", "android/app/src/main/AndroidManifest.xml", "android/app/src/main/java/id/dw/terminal/MainActivity.kt", "android/app/src/main/java/id/dw/terminal/TerminalApi.kt", "android/app/src/main/java/id/dw/terminal/TerminalOutbox.kt"), "device_or_manual_workflow", None, "Authenticated mailbox and Android client."),
    ComponentSpec("hosted_memory_services", "infrastructure", ("services/dw-memory-gateway/src/worker.ts", "services/dw-memory-gateway/src/auth.ts", "services/dw-memory-service/dw_memory_service/app.py", "services/dw-memory-service/dw_memory_service/integrity.py"), "external_service", None, "Hosted gateway and memory service."),
    ComponentSpec("operations_and_identity", "operations", ("dw_engine/health.py", "dw_engine/identity.py"), "runtime", "operations_readiness", "Local diagnostics and identity."),
    ComponentSpec("media_processing", "multimodal", ("dw_engine/media.py",), "runtime", "media_processing", "Consent and digest-gated local PDF/image/audio/video processing; readiness is runtime-dependent and modality-specific acceptance remains separate."),
    ComponentSpec("roadmap_integrity", "assurance", ("dw_engine/roadmap_integrity.py", "scripts/validate_roadmap_integrity.py"), "runtime", None, "Read-only consistency audit for official Phase 0–9 status, implementation queue, authorization, and Owner acceptance evidence."),
    ComponentSpec("self_model_introspection", "introspection", ("dw_engine/self_model.py",), "runtime", "self_awareness", "Read-only self-description from identity and registered capability contracts."),
)

_SOURCE_SUFFIXES = {
    ".py", ".pyi", ".kt", ".java", ".kts", ".gradle", ".ts", ".tsx",
    ".js", ".mjs", ".cjs", ".go", ".rs", ".sh", ".sql",
}
_IGNORED_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", "node_modules", "build", "dist", ".gradle", ".mypy_cache", ".ruff_cache"}


# Canonical state ownership for the Python runtime. These are logical owners;
# adapters may read/write through them but must not introduce competing stores.
STATE_OWNER_MAP = {
    "brain_objectives": "dw_engine/brain/objectives.py",
    "brain_checkpoint_and_reconciliation": "dw_engine/brain/state.py",
    "task_lifecycle": "dw_engine/task_ledger.py",
    "engineering_journal": "dw_engine/memory.py",
    "knowledge": "dw_engine/knowledge.py",
    "conversation_generation": "dw_engine/conversation.py",
    "terminal_mailbox_history": "dw_engine/terminal.py",
    "recovery_policy": "dw_engine/recovery.py",
    "context_recovery_checkpoint": "dw_engine/context_recovery.py",
    "self_coding_acceptance": "dw_engine/self_coding_acceptance.py",
    "runtime_composition": "dw_engine/runtime.py",
}


def _repository_source_paths(root: Path) -> tuple[list[str], str]:
    """Prefer Git's tracked inventory; fall back to a bounded filesystem walk."""
    try:
        result = subprocess.run(
            ["git", "ls-files", "-z"], cwd=root, capture_output=True,
            check=True, timeout=10, shell=False,
        )
        paths = [item.decode("utf-8") for item in result.stdout.split(b"\0") if item]
        return sorted(path for path in paths if Path(path).suffix.lower() in _SOURCE_SUFFIXES), "git_tracked"
    except (OSError, subprocess.SubprocessError):
        found: list[str] = []
        for directory, dirs, files in __import__("os").walk(root):
            dirs[:] = [name for name in dirs if name not in _IGNORED_DIRS]
            base = Path(directory)
            for name in files:
                path = base / name
                if path.suffix.lower() in _SOURCE_SUFFIXES:
                    found.append(path.relative_to(root).as_posix())
        return sorted(found), "filesystem_fallback"


def _owner_for_path(path: str, module_owners: dict[str, str]) -> str | None:
    if path in module_owners:
        return module_owners[path]
    if path.startswith("dw_training/"):
        return "native_training"
    if path.startswith("dw_engine/brain/"):
        return "control_plane"
    if path.startswith("dw_engine/"):
        return None
    if path.startswith("android/"):
        return "terminal_and_android"
    if path.startswith("services/"):
        return "hosted_memory_services"
    if path.startswith(".github/"):
        return "github_coordination"
    if path.startswith("scripts/"):
        return "runtime_composition"
    if path.startswith("tests/"):
        return "test_support"
    if path.startswith("migrations/"):
        return "hosted_memory_services"
    return None


def audit_repository_integration(repository: Path, *, capability_health: Iterable[dict] = ()) -> dict:
    """Report file ownership, real Brain handler bindings, and gated integrations."""
    root = Path(repository).resolve(strict=True)
    repository_audit = audit_complete_repository(root)
    health = {item.get("name"): item for item in capability_health}
    module_owners = {
        path: spec.name for spec in COMPONENTS for path in spec.modules
    }
    components = []
    missing_runtime: list[str] = []
    missing_all: list[str] = []
    for spec in COMPONENTS:
        missing = [path for path in spec.modules if not (root / path).is_file()]
        missing_all.extend(missing)
        if spec.activation == "runtime":
            missing_runtime.extend(missing)
        cap = health.get(spec.brain_capability) if spec.brain_capability else None
        if spec.brain_capability and cap is None:
            binding = "capability_not_registered"
            bound_operations: list[str] = []
            unbound_operations: list[str] = []
        elif spec.brain_capability and not cap.get("healthy", False):
            binding = "registered_but_not_fully_bound"
            bound_operations = list(cap.get("bound_operations", ()))
            unbound_operations = list(cap.get("unbound_operations", ()))
        elif spec.brain_capability:
            binding = "brain_bound"
            bound_operations = list(cap.get("bound_operations", ()))
            unbound_operations = list(cap.get("unbound_operations", ()))
        else:
            binding = "separate_activation_boundary"
            bound_operations = []
            unbound_operations = []
        components.append({
            **asdict(spec), "missing_modules": missing,
            "files_present": len(spec.modules) - len(missing),
            "files_expected": len(spec.modules), "binding_status": binding,
            "bound_operations": bound_operations,
            "unbound_operations": unbound_operations,
            "present": not missing,
        })

    source_paths, inventory_source = _repository_source_paths(root)
    file_owners = {path: _owner_for_path(path, module_owners) for path in source_paths}
    unclassified = sorted(path for path, owner in file_owners.items() if owner is None)
    classified = len(source_paths) - len(unclassified)
    capability_inventory = []
    capability_binding_gaps = []
    for item in sorted(health.values(), key=lambda row: str(row.get("name", ""))):
        bound = sorted(set(item.get("bound_operations", ())))
        unbound = sorted(set(item.get("unbound_operations", ())))
        available = item.get("available") is True
        binding_status = (
            "unavailable" if not available
            else "fully_bound" if not unbound
            else "partially_bound"
        )
        capability_inventory.append({
            "name": item.get("name"),
            "domain": item.get("domain", "unknown"),
            "version": item.get("version", "unknown"),
            "available": available,
            "binding_status": binding_status,
            "declared_operations": sorted(set(item.get("operations", ())) | set(bound) | set(unbound)),
            "bound_operations": bound,
            "unbound_operations": unbound,
        })
        if available and unbound:
            capability_binding_gaps.append(str(item.get("name")))

    component_gaps = [
        item["name"] for item in components
        if item["brain_capability"] and not item["optional"]
        and item["binding_status"] != "brain_bound"
    ]
    gaps = sorted(set(capability_binding_gaps) | set(component_gaps))
    status = (
        "integration_gaps"
        if missing_runtime or gaps or unclassified or repository_audit["status"] != "inventory_complete"
        else "integrated_with_gated_boundaries"
    )
    return {
        "schema_version": 3,
        "repository": root.name,
        "status": status,
        "component_count": len(components),
        "components": components,
        "brain_bound_component_count": sum(item["binding_status"] == "brain_bound" for item in components),
        "brain_binding_gaps": component_gaps,
        "integration_gaps": gaps,
        "capability_inventory": capability_inventory,
        "capability_count": len(capability_inventory),
        "fully_bound_capability_count": sum(item["binding_status"] == "fully_bound" for item in capability_inventory),
        "capability_binding_gaps": capability_binding_gaps,
        "state_ownership": dict(STATE_OWNER_MAP),
        "missing_runtime_files": sorted(set(missing_runtime)),
        "missing_catalog_files": sorted(set(missing_all)),
        "repository_audit": repository_audit,
        "source_inventory": {
            "source": inventory_source,
            "source_file_count": len(source_paths),
            "classified_source_file_count": classified,
            "unclassified_source_file_count": len(unclassified),
            "coverage_rate": round(classified / len(source_paths), 4) if source_paths else 1.0,
            "unclassified_source_files": unclassified,
            "classified_files_by_owner": {
                name: sum(owner == name for owner in file_owners.values())
                for name in sorted({owner for owner in file_owners.values() if owner})
            },
        },
        "gated_activation_lanes": [
            "explicit_provider_inference", "explicit_patch_execution",
            "explicit_github_writes", "manual_memory_sync",
            "terminal_runner_and_android_device_acceptance",
            "hosted_service_and_production_observability",
        ],
        "limitations": [
            "File ownership and handler binding are static integration evidence, not proof of end-to-end behavior.",
            "Only explicitly bound Brain operations are callable through the control plane.",
            "Provider calls, patch writes, GitHub writes, memory sync, deployment and device actions retain separate authorization.",
            "This audit performs no network, inference, database mutation or deployment.",
        ],
    }
