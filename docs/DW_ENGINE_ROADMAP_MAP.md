# DW Engine-Aligned Roadmap Map

**Canonical source map:** `ROADMAP.txt`  
**Audited main baseline:** `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5` (2026-12-31)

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
Owner: provider selection and conversation generation; no hidden fallback. Local history compaction is adapted from mini-SWE-agent (MIT) and remains inside DW.

#### Phase 1 cognitive sub-phases (backlog within Phase 1)

These are four ordered development tracks, not new numbered roadmap phases.
They do not alter `roadmap_execution.json`, implementation queue, accepted
phases, or the current Phase 7 active pointer.

| Sub-phase | Focus | Existing integration owners | Required acceptance |
|---|---|---|---|
| 1.A Semantic request understanding | Semantic intent, entity resolution, coreference/reference resolution, ambiguity handling | `dw_engine/intent.py`, `dw_engine/conversation.py`, `dw_engine/brain/controller.py` | Paraphrase coverage, correct cross-turn references, ambiguity handling, fail-closed routing |
| 1.B Conversation state and context | Turn-act/state tracking, topic tracking, relevant context selection, decision-preserving summaries | `dw_engine/conversation.py`, `dw_engine/terminal_runner.py`, `dw_engine/response_quality.py` | Multi-turn, interruption/resume, correction, context-budget and isolation tests |
| 1.C Hybrid semantic memory | Lexical + local semantic retrieval, metadata filters, reranking, deduplication, freshness and provenance | `dw_engine/knowledge_retrieval.py`, `dw_engine/semantic_embeddings.py`, `dw_engine/terminal_runner.py`, `dw_engine/conversation.py` | Paraphrase/cross-session benchmark with precision, recall, ranking, provenance, isolation and latency |
| 1.D Multi-step reasoning and answer verification | Decomposition, hypothesis/evidence mapping, constraints, contradiction and uncertainty checks, answer completeness | `dw_engine/reasoning.py`, `dw_engine/problem_analysis.py`, `dw_engine/response_quality.py`, `dw_engine/research_verifier.py`, `dw_engine/conversation.py` | Multi-part answer completeness, evidence grounding, contradiction handling and calibrated uncertainty |

Implementation rule: audit and reuse the existing owner modules first; connect
each change through ConversationEngine and UnifiedBrain; add no duplicate
conversation, memory, planner, Brain, or validator owner. Retrieval telemetry
must distinguish retrieved, selected, and actually-used context. Local semantic
retrieval must work offline without paid services or implicit provider fallback.
Dynamic tool orchestration remains governed by Phase 2/7 capability policy;
task execution remains under Phase 4/7; continuous learning and model promotion
remain under Phase 9. These sub-phases do not expand owner authorization.

### Phase 2 — Unified Brain and objectives
Source: `dw_engine/brain/contracts.py`, `dw_engine/brain/controller.py`, `dw_engine/brain/objectives.py`,
`dw_engine/brain/orchestration.py`, `dw_engine/brain/registry.py`, `dw_engine/brain/state.py`, `dw_engine/brain/governance.py`,
`dw_engine/goals.py`, `dw_engine/problem_analysis.py`.
Tests: `tests/test_unified_brain.py`, `tests/test_brain_hardening.py`,
`tests/test_brain_objective_lifecycle.py`, `tests/test_runtime_graph_integration.py`.
Single owner: `ObjectiveEngine` in `dw_engine/brain/objectives.py`.
The PR #277 revision injects this same instance into
`dw_engine/brain/lifecycle.py`; the adapter owns operation journaling only.
Shared-engine identity, restart and end-to-end lifecycle tests passed in the
validation bundle. Formal phase acceptance remains separate.

### Phase 3 — Repository and coding intelligence
Source: `dw_engine/repository.py`, `dw_engine/repository_audit.py`, `dw_engine/graph.py`,
`dw_engine/search.py`, `dw_engine/architecture_analysis.py`, `dw_engine/impact.py`,
`local_coding_engine.py`, `dw_engine/code_extraction.py`, `dw_engine/language_validation.py`,
`dw_engine/toolchains.py`, `dw_engine/sql_migration_review.py`, `dw_engine/algorithm_verification.py`,
`dw_engine/native_engine.py`, `dw_engine/native_pipeline.py`.
Tests: `tests/test_repository_search.py`,
`tests/test_repository_graph_and_diff_chunks.py`,
`tests/test_repository_impact.py`, `tests/test_repository_audit_callers.py`,
`tests/test_multilanguage_support.py`, `tests/test_dw_native_engine.py`.
Owner: local source/repository understanding and coding proposals; not execution.

### Phase 4 — Task lifecycle and execution
Source: `dw_engine/planning.py`, `dw_engine/goals.py`, `dw_engine/execution.py`,
`dw_engine/pipeline.py`, `dw_engine/runner.py`, `dw_engine/worker.py`, `dw_engine/workflow.py`,
`dw_engine/task_ledger.py`, `dw_engine/patches.py`, `dw_engine/validation.py`, `dw_engine/quality.py`,
`dw_engine/autonomy.py`, `dw_engine/recovery.py`.
Tests: `tests/test_task_ledger.py`, `tests/test_workflow_runtime.py`,
`tests/test_runtime_worker.py`, `tests/test_engineering_execution_acceptance.py`,
`tests/test_validation_evidence.py`, `tests/test_recovery_agent.py`.
Owner: plan, ledger, executor, validator, evidence and safe recovery.
TaskLedger records state; it is not an executor.

### Phase 5 — Memory and knowledge
Source: `dw_engine/memory.py`, `engineering_memory.py`,
`dw_engine/workflow_memory.py`, `dw_engine/knowledge.py`, `dw_engine/domain_knowledge.py`,
`dw_engine/knowledge_retrieval.py`, `dw_engine/knowledge_crypto.py`, `dw_engine/knowledge_key.py`,
`dw_engine/knowledge_backup.py`, `dw_engine/knowledge_paths.py`, `dw_engine/memory_merge.py`,
`dw_engine/memory_outbox.py`, `dw_engine/memory_sync.py`, `dw_engine/memory_sync_client.py`,
`dw_engine/memory_sync_contracts.py`, `dw_engine/github_memory.py`, `dw_engine/verified_learning_sync.py`.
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
Owner: composition and end-to-end wiring only; no new specialist engine. PR #309 also integrated `mechanical_engineering` and `historical_market_analysis` into the existing Unified Brain registry and component inventory. The remaining Terminal coding-request write route is still a separate Phase 7 gap.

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
Roadmap integrity: `dw_engine/roadmap_integrity.py` and
`scripts/validate_roadmap_integrity.py`; read-only validator registered in the
runtime component catalog and executed by CI.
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
  `BrainSnapshotCodec.kt`, `BrainLanguage.kt`, `BrainLogic.kt`,
  `BrainNaturalReplies.kt`, `BrainNeuralWriter.kt`, `BrainTextRelations.kt`,
  `AndroidSafeBootstrapPolicy.kt`, `CodeTaskContract.kt`,
  `LearningEvaluationGate.kt`, `MediaEvidenceManifest.kt`,
  `NativeCodingEngine.kt`, `NativeCognitiveEngine.kt`, `NativeSelfModel.kt`,
  `UnifiedBrainCapabilityCoverage.kt`.

**Contracts/policy/planning/execution/evidence/recovery**
- `android/app/src/main/java/id/dw/terminal/core/contracts/TaskContracts.kt`, `android/app/src/main/java/id/dw/terminal/core/policy/CapabilityPolicy.kt`,
  `android/app/src/main/java/id/dw/terminal/core/planning/TaskPlanner.kt`, `android/app/src/main/java/id/dw/terminal/core/execution/BoundedExecutor.kt`,
  `android/app/src/main/java/id/dw/terminal/core/validation/EvidenceVerifier.kt`, `android/app/src/main/java/id/dw/terminal/core/recovery/RecoveryCoordinator.kt`.

**Persistence/inference/knowledge/media**
- `android/app/src/main/java/id/dw/terminal/core/crypto/AndroidCoreCrypto.kt`, `android/app/src/main/java/id/dw/terminal/core/memory/LocalConversationMemory.kt`,
  `AndroidMemorySyncOutbox.kt`, `EncryptedKnowledgeBackup.kt`,
  `KnowledgeJournalIntegrity.kt`, `MemorySyncContract.kt`,
  `android/app/src/main/java/id/dw/terminal/core/inference/LocalInferenceProvider.kt`,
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
