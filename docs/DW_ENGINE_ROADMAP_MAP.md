# DW Engine-Aligned Roadmap Map

**Canonical source map:** `ROADMAP.txt`  
**Audited main baseline:** `792c48909500ad0c8b92e2478ee174b5d9323411`

## Architecture rules

- Python composition root: `dw_engine/runtime.py`; Python control plane:
  `dw_engine/brain/controller.py`.
- Android composition root: `android/app/src/main/java/id/dw/terminal/core/DwCoreRuntime.kt`;
  Android is a separate Kotlin runtime in Phase 13.
- One owner per state domain per runtime. Shared contracts do not create a third
  runtime. A file may be called from multiple modules but has one primary owner.
- Canonical lifecycle: Request → Brain/Policy → Objective/Plan → TaskLedger →
  Executor → Validator → Evidence → Memory/Checkpoint → Response.
- Audit source and callers before adding code. Missing binding is fixed at the
  existing composition/registry boundary before creating another module.

## Python phase ownership

### Phase 1 — Inference and conversation
Source: `llm_provider.py`, `dw_engine/inference.py`,
`dw_engine/conversation.py`.
Integration: `dw_engine/brain/controller.py`.
Tests: `tests/test_inference_engine.py`, `tests/test_inference_probe.py`,
`tests/test_conversation.py`, `tests/test_brain_conversation_acceptance.py`.
Owner: provider selection and conversation generation; no hidden fallback.

### Phase 2 — Unified Brain and objectives
Source: `dw_engine/brain/contracts.py`, `controller.py`, `objectives.py`,
`orchestration.py`, `registry.py`, `state.py`, `governance.py`,
`dw_engine/goals.py`, `dw_engine/problem_analysis.py`.
Tests: `tests/test_unified_brain.py`, `tests/test_brain_hardening.py`,
`tests/test_brain_objective_lifecycle.py`, `tests/test_runtime_graph_integration.py`.
Single owner: `ObjectiveEngine` in `dw_engine/brain/objectives.py`.
PR #277's `dw_engine/brain/lifecycle.py` currently creates a second
ObjectiveEngine; consolidate before merge.

### Phase 3 — Repository and coding intelligence
Source: `dw_engine/repository.py`, `repository_audit.py`, `graph.py`,
`search.py`, `architecture_analysis.py`, `impact.py`,
`local_coding_engine.py`, `code_extraction.py`, `language_validation.py`,
`toolchains.py`, `sql_migration_review.py`, `algorithm_verification.py`,
`native_engine.py`, `native_pipeline.py`.
Tests: `tests/test_repository_search.py`,
`tests/test_repository_graph_and_diff_chunks.py`,
`tests/test_repository_impact.py`, `tests/test_repository_audit_callers.py`,
`tests/test_multilanguage_support.py`, `tests/test_dw_native_engine.py`.
Owner: local source/repository understanding and coding proposals; not execution.

### Phase 4 — Task lifecycle and execution
Source: `dw_engine/planning.py`, `goals.py`, `execution.py`,
`pipeline.py`, `runner.py`, `worker.py`, `workflow.py`,
`task_ledger.py`, `patches.py`, `validation.py`, `quality.py`,
`autonomy.py`, `recovery.py`.
Tests: `tests/test_task_ledger.py`, `tests/test_workflow_runtime.py`,
`tests/test_runtime_worker.py`, `tests/test_engineering_execution_acceptance.py`,
`tests/test_validation_evidence.py`, `tests/test_recovery_agent.py`.
Owner: plan, ledger, executor, validator, evidence and safe recovery.
TaskLedger records state; it is not an executor.

### Phase 5 — Memory and knowledge
Source: `dw_engine/memory.py`, `engineering_memory.py`,
`workflow_memory.py`, `knowledge.py`, `domain_knowledge.py`,
`knowledge_retrieval.py`, `knowledge_crypto.py`, `knowledge_key.py`,
`knowledge_backup.py`, `knowledge_paths.py`, `memory_merge.py`,
`memory_outbox.py`, `memory_sync.py`, `memory_sync_client.py`,
`memory_sync_contracts.py`, `github_memory.py`, `verified_learning_sync.py`.
Tests: `tests/test_engineering_memory.py`, `tests/test_knowledge.py`,
`tests/test_knowledge_encryption.py`, `tests/test_knowledge_retrieval.py`,
`tests/test_memory_merge.py`, `tests/test_memory_outbox.py`,
`tests/test_memory_sync.py`, `tests/test_repository_lifecycle_acceptance.py`.
Owner: distinct journal, task ledger, knowledge and sync contracts; never merge
their ownership merely because all persist data.

### Phase 6 — Multimodal
Source: `dw_engine/media.py`,
`scripts/prepare_local_multimodal_runtimes.sh`,
`docs/MULTIMODAL_LOCAL_RUNTIME.md`.
Tests: `tests/test_media.py`.
Owner: bounded media intake and modality-specific adapters; report support
separately for PDF/OCR/STT/TTS/VLM/video.

### Phase 7 — Python runtime integration
Source: `dw_engine/runtime.py`, `dw_engine/integration.py`,
`dw_engine/health.py`, `dw_engine/cli.py`, `dw_engine/terminal.py`,
`dw_engine/terminal_runner.py`.
Integration surfaces: `dw_engine/brain/controller.py`,
`dw_engine/brain/registry.py`, `dw_engine/brain/orchestration.py`.
Tests: `tests/test_runtime_graph_integration.py`,
`tests/test_cross_language_runtime_callers.py`,
`tests/test_unified_brain.py`, `tests/test_terminal_runner_roundtrip.py`,
`tests/test_repository_lifecycle_acceptance.py`.
Owner: composition and end-to-end wiring only; no new specialist engine.

### Phase 8 — Security/reliability/operations
Source: `dw_engine/brain/governance.py`, `dw_engine/safe_bootstrap.py`,
`dw_engine/identity.py`, `dw_engine/recovery.py`, `dw_engine/health.py`,
`docs/THREAT_MODEL.md`, `docs/SECURITY_BASELINE.md`.
Tests: `tests/test_brain_hardening.py`, `tests/test_runtime_health.py`,
`tests/test_recovery_agent.py`, `tests/test_knowledge_paths.py`.
Owner: audit and reliability evidence; critical security changes remain
separately approval-gated.

### Phase 9 — Evolution/QA
Source: `dw_engine/evolution.py`, `dw_engine/quality.py`,
`dw_engine/validation.py`, `dw_engine/review.py`,
`dw_engine/research_verifier.py`, `dw_engine/native_learning.py`,
`dw_engine/native_patch_validation.py`, `roadmap_dispatcher.py`,
`roadmap_execution.json`, `roadmap_evidence.json`.
Tests: `tests/test_validation_evidence.py`,
`tests/test_repository_audit_callers.py`, `tests/test_dw_native_engine.py`,
`tests/test_workflow_runtime.py`.
Owner: exact-commit evidence, regression and roadmap integrity.

### Phase 10 — Optional ChatGPT ↔ DW bridge
Source: `services/dw-memory-gateway/`, `dw_engine/github.py`,
`dw_engine/github_public.py`, `dw_engine/terminal.py`,
`dw_engine/terminal_runner.py`, `.github/workflows/dw-memory-gateway.yml`.
Status: workstream complete; optional adapter, not Core or inference host.

### Phase 11 — Public research
Source: `dw_engine/research_agent.py`, `dw_engine/research_verifier.py`,
`dw_engine/networking.py`, Brain integration in `dw_engine/brain/controller.py`.
Tests: `tests/test_research_agent.py`, `tests/test_research_verifier.py`.
Owner: public source retrieval and verification; not local repository search.

### Phase 12 — Cross-runtime contracts/acceptance
Source: `dw_engine/contracts.py`, `dw_engine/brain/contracts.py`,
`dw_engine/memory_sync_contracts.py`,
`tests/test_cross_language_runtime_callers.py`,
`tests/test_repository_lifecycle_acceptance.py`,
`DW_ACCEPTANCE_MATRIX.md`, `DW_CAPABILITY_ACCEPTANCE.md`,
`docs/FINAL_VALIDATION_CAMPAIGN.md`, `roadmap_evidence.json`.
Owner: shared golden vectors and acceptance bundle before Android focus.

## Android source map — Phase 13

For abbreviated Kotlin paths in this section, the prefix is
`android/app/src/main/java/id/dw/terminal/core/`.

The following Kotlin files already exist in the audited tree. Their presence
does not prove they are all wired, tested, or device-accepted.

**Composition/Brain**
- `android/app/src/main/java/id/dw/terminal/core/DwCoreRuntime.kt`
- `android/app/src/main/java/id/dw/terminal/core/brain/BrainConversationEngine.kt`
- `android/app/src/main/java/id/dw/terminal/core/brain/BrainObjectiveEngine.kt`, `BrainStateReconciler.kt`,
  `BrainControlCycle.kt`, `BrainEngineeringEngine.kt`,
  `BrainReasoningEngine.kt`, `BrainMediaProcessor.kt`,
  `BrainSnapshotCodec.kt`, `UnifiedBrainCapabilityCoverage.kt`.

**Contracts/policy/planning/execution/evidence/recovery**
- `android/app/src/main/java/id/dw/terminal/core/contracts/TaskContracts.kt`, `android/app/src/main/java/id/dw/terminal/core/policy/CapabilityPolicy.kt`,
  `android/app/src/main/java/id/dw/terminal/core/planning/TaskPlanner.kt`, `android/app/src/main/java/id/dw/terminal/core/execution/BoundedExecutor.kt`,
  `android/app/src/main/java/id/dw/terminal/core/validation/EvidenceVerifier.kt`, `android/app/src/main/java/id/dw/terminal/core/recovery/RecoveryCoordinator.kt`.

**Persistence/inference/knowledge/media**
- `android/app/src/main/java/id/dw/terminal/core/crypto/AndroidCoreCrypto.kt`, `android/app/src/main/java/id/dw/terminal/core/memory/LocalConversationMemory.kt`,
  `AndroidMemorySyncOutbox.kt`, `EncryptedKnowledgeBackup.kt`,
  `KnowledgeJournalIntegrity.kt`, `android/app/src/main/java/id/dw/terminal/core/inference/LocalInferenceProvider.kt`,
  `LlamaCppInferenceProvider.kt`, `LocalModelManager.kt`,
  `android/app/src/main/java/id/dw/terminal/core/knowledge/BuiltinDomainKnowledge.kt`, `android/app/src/main/java/id/dw/terminal/core/media/OfflineSpeechCapture.kt`.

**Engineering/sandbox/operations**
- `android/app/src/main/java/id/dw/terminal/core/engineering/AuthorizedPatchPipeline.kt`,
  `IsolatedJavaScriptPatchValidators.kt`, `android/app/src/main/java/id/dw/terminal/core/sandbox/AlgorithmSandboxClient.kt`,
  `AlgorithmSandboxService.kt`, `RestrictedAlgorithmSandbox.kt`,
  `android/app/src/main/java/id/dw/terminal/core/operational/AndroidResourceMonitor.kt`,
  `GitHubReadOnlyAdapter.kt`, `android/app/src/main/java/id/dw/terminal/core/workspace/OwnerWorkspaceGrantManager.kt`.

Android tests include:
- `android/app/src/test/java/id/dw/terminal/core/brain/`
- `android/app/src/test/java/id/dw/terminal/core/planning/`
- `android/app/src/androidTest/java/id/dw/terminal/core/DwCoreRuntimeRecoveryTest.kt`

## Anti-duplication gate

Before adding any module, identify existing owner, caller, state store, and
integration test. If the gap is a missing binding, repair the binding. If the
source is broken, fix the source. Reject parallel Brain, ObjectiveEngine,
Planner, Ledger, Executor, Validator, MemoryStore or RecoveryCoordinator in
the same runtime. Platform-specific counterparts are allowed only as separate
runtimes using shared contracts.
