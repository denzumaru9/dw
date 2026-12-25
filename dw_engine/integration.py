"""Repository-wide component map and honest integration readiness audit."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

@dataclass(frozen=True)
class ComponentSpec:
    name: str
    domain: str
    modules: tuple[str, ...]
    activation: str
    brain_capability: str | None = None
    description: str = ""

COMPONENTS = (
    ComponentSpec("control_plane","governance",("dw_engine/brain/controller.py","dw_engine/brain/orchestration.py","dw_engine/brain/registry.py","dw_engine/brain/governance.py","dw_engine/brain/objectives.py","dw_engine/brain/state.py"),"runtime","control_cycle","Unified Brain policy and coordination."),
    ComponentSpec("runtime_composition","runtime",("dw_engine/runtime.py","dw_engine/workflow.py","dw_engine/cli.py","dw_engine/__main__.py"),"runtime",None,"Composition root and operator entry points."),
    ComponentSpec("repository_intelligence","understanding",("dw_engine/repository.py","dw_engine/graph.py","dw_engine/search.py","dw_engine/architecture_analysis.py","dw_context_engine.py"),"runtime","repository_intelligence","Inventory, graph, search and context."),
    ComponentSpec("instruction_and_planning","planning",("dw_engine/intent.py","dw_engine/clarification.py","dw_engine/goals.py","dw_engine/planning.py","dw_engine/contracts.py"),"runtime","task_planning","Intent, task contracts and dependency planning."),
    ComponentSpec("native_engineering","engineering",("dw_engine/native_engine.py","dw_engine/native_pipeline.py","dw_engine/native_patch.py","dw_engine/native_patch_impact.py","dw_engine/native_patch_review.py","dw_engine/native_patch_validation.py","dw_engine/native_learning.py"),"runtime","native_engineering","Read-only proposal, patch review and evidence intake."),
    ComponentSpec("model_coding","inference",("llm_provider.py","gemini_runner.py","local_coding_engine.py","dw_engine/code_extraction.py","dw_engine/reasoning.py"),"explicit_provider","provider_inference","Provider configuration and coding adapters."),
    ComponentSpec("execution_and_toolchains","execution",("dw_engine/execution.py","dw_engine/worker.py","dw_engine/runner.py","dw_engine/toolchains.py","dw_engine/paths.py"),"explicit_authorization",None,"Confined patch execution and isolated external worktrees."),
    ComponentSpec("validation_and_assurance","assurance",("dw_engine/validation.py","dw_engine/quality.py","dw_engine/review.py","dw_engine/algorithm_verification.py","dw_engine/language_validation.py","dw_engine/sql_migration_review.py"),"runtime","quality_assurance","Validation, quality and review coverage."),
    ComponentSpec("memory_and_knowledge","continuity",("dw_engine/memory.py","dw_engine/knowledge.py","dw_engine/knowledge_retrieval.py","dw_engine/task_ledger.py","dw_engine/memory_outbox.py","dw_engine/memory_sync.py","dw_engine/memory_sync_client.py","dw_engine/memory_sync_contracts.py","dw_engine/memory_merge.py","dw_engine/workflow_memory.py","dw_engine/verified_learning_sync.py","engineering_memory.py"),"runtime_and_explicit_sync","engineering_memory","Journal, ledger, knowledge and opt-in sync."),
    ComponentSpec("recovery_and_evolution","continuity",("dw_engine/recovery.py","recovery_agent.py","dw_engine/autonomy.py","dw_engine/evolution.py"),"runtime","recovery_policy","Bounded recovery and evidence-gated evolution."),
    ComponentSpec("github_coordination","integration",("dw_engine/github.py","dw_engine/github_cli.py","dw_engine/github_memory.py"),"explicit_github_action",None,"PR planning and GitHub adapter."),
    ComponentSpec("terminal_and_android","transport",("dw_engine/terminal.py","dw_engine/terminal_runner.py","android/app/src/main/AndroidManifest.xml","android/app/src/main/java/id/dw/terminal/MainActivity.kt","android/app/src/main/java/id/dw/terminal/TerminalApi.kt","android/app/src/main/java/id/dw/terminal/TerminalOutbox.kt"),"device_or_manual_workflow",None,"Authenticated mailbox and Android client."),
    ComponentSpec("hosted_memory_services","infrastructure",("services/dw-memory-gateway/src/worker.ts","services/dw-memory-gateway/src/auth.ts","services/dw-memory-service/dw_memory_service/app.py","services/dw-memory-service/dw_memory_service/integrity.py"),"external_service",None,"Hosted gateway and memory service."),
    ComponentSpec("operations_and_identity","operations",("dw_engine/health.py","dw_engine/identity.py"),"runtime","operations_readiness","Local diagnostics and identity."),
)

def audit_repository_integration(repository: Path, *, capability_health: Iterable[dict] = ()) -> dict:
    """Compare catalog file coverage with actual local Brain handler bindings."""
    root=Path(repository).resolve(strict=True)
    health={item.get("name"):item for item in capability_health}
    components=[]; missing_runtime=[]; missing_all=[]
    for spec in COMPONENTS:
        missing=[p for p in spec.modules if not (root/p).is_file()]
        missing_all.extend(missing)
        if spec.activation=="runtime": missing_runtime.extend(missing)
        cap=health.get(spec.brain_capability) if spec.brain_capability else None
        if spec.brain_capability and cap is None: binding="capability_not_registered"
        elif spec.brain_capability and not cap.get("healthy",False): binding="registered_but_not_fully_bound"
        elif spec.brain_capability: binding="brain_bound"
        else: binding="separate_activation_boundary"
        components.append({**asdict(spec),"missing_modules":missing,"files_present":len(spec.modules)-len(missing),"files_expected":len(spec.modules),"binding_status":binding,"present":not missing})
    gaps=[x["name"] for x in components if x["brain_capability"] and x["binding_status"]!="brain_bound"]
    return {"schema_version":1,"repository":root.name,"status":"integrated_with_gated_boundaries" if not missing_runtime and not gaps else "integration_gaps","component_count":len(components),"components":components,"brain_bound_component_count":sum(x["binding_status"]=="brain_bound" for x in components),"brain_binding_gaps":gaps,"missing_runtime_files":sorted(set(missing_runtime)),"missing_catalog_files":sorted(set(missing_all)),"gated_activation_lanes":["explicit_provider_inference","explicit_patch_execution","explicit_github_writes","manual_memory_sync","terminal_runner_and_android_device_acceptance","hosted_service_and_production_observability"],"limitations":["File presence is inventory coverage, not behavioral proof.","Handler registration is not external service or device health.","Provider calls, patch writes, GitHub writes, memory sync, deployment and device actions retain separate authorization.","This audit performs no network, inference, database mutation or deployment."]}
