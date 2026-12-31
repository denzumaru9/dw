# Python DW ↔ Android/Kotlin Module Map — Phase 13

Kotlin paths in the table are relative to
`android/app/src/main/java/id/dw/terminal/` unless a full path is shown.

This is a cross-platform source/contract map for Phase 13, not permission to
start Android implementation before its phase is authorized.

| Domain | Python source | Existing Kotlin source | Phase 13 requirement |
|---|---|---|---|
| Runtime | `dw_engine/runtime.py` | `core/DwCoreRuntime.kt` | One composition root per platform |
| Brain | `dw_engine/brain/controller.py`, `dw_engine/brain/orchestration.py`, `dw_engine/brain/registry.py`, `dw_engine/brain/state.py` | `core/brain/BrainControlCycle.kt`, `BrainStateReconciler.kt` | Same capability and state contracts |
| Objective | `dw_engine/brain/objectives.py` | `core/brain/BrainObjectiveEngine.kt` | One owner per runtime |
| Conversation/inference | `dw_engine/conversation.py`, `dw_engine/inference.py`, root `llm_provider.py` | `BrainConversationEngine.kt`, `LocalConversationMemory.kt`, `LocalInferenceProvider.kt`, `LlamaCppInferenceProvider.kt`, `LocalModelManager.kt` | Explicit inference boundary and context parity |
| Planning | `dw_engine/planning.py`, `dw_engine/goals.py`, `dw_engine/problem_analysis.py` | `core/planning/TaskPlanner.kt` | Same DAG and ordering semantics |
| Policy | `dw_engine/brain/governance.py`, `dw_engine/identity.py` | `core/policy/CapabilityPolicy.kt`, `AndroidSafeBootstrapPolicy.kt` | Fail-closed parity |
| Execution | `dw_engine/execution.py`, `dw_engine/pipeline.py`, `dw_engine/runner.py`, `dw_engine/worker.py` | `core/execution/BoundedExecutor.kt` | Bounds, authorization, cancellation |
| Validation/evidence | `dw_engine/validation.py`, `dw_engine/quality.py` | `core/validation/EvidenceVerifier.kt`, `LearningEvaluationGate.kt` | Same evidence/terminal state contract |
| Recovery | `dw_engine/recovery.py`, `dw_engine/task_ledger.py`, `dw_engine/memory.py` | `core/recovery/RecoveryCoordinator.kt`, `BrainSnapshotCodec.kt` | Restart and replay rules |
| Memory/knowledge | `dw_engine/memory.py`, `dw_engine/knowledge.py`, `dw_engine/knowledge_retrieval.py`, `dw_engine/knowledge_backup.py`, `memory_sync*.py` | `core/memory/LocalConversationMemory.kt`, `AndroidMemorySyncOutbox.kt`, `EncryptedKnowledgeBackup.kt`, `KnowledgeJournalIntegrity.kt`, `MemorySyncContract.kt`, `core/knowledge/BuiltinDomainKnowledge.kt` | Consent, provenance, integrity, retention, sync |
| Repository/coding | `dw_engine/repository_audit.py`, `dw_engine/graph.py`, `local_coding_engine.py`, `dw_engine/native_pipeline.py` | `BrainEngineeringEngine.kt`, `core/engineering/AuthorizedPatchPipeline.kt` | Proposal vs execution boundaries |
| Reasoning | `dw_engine/reasoning.py` | `core/brain/BrainReasoningEngine.kt` | Shared diagnosis fixtures |
| Multimodal | `dw_engine/media.py` | `core/brain/BrainMediaProcessor.kt`, `core/media/OfflineSpeechCapture.kt` | Per-modality support and limits |
| Operations | `dw_engine/health.py`, `dw_engine/safe_bootstrap.py` | `core/operational/AndroidResourceMonitor.kt` | Readiness/resource parity |

Kotlin paths are relative to
`android/app/src/main/java/id/dw/terminal/`.

## Shared contract files

- `dw_engine/contracts.py`
- `dw_engine/brain/contracts.py`
- `dw_engine/memory_sync_contracts.py`
- `android/app/src/main/java/id/dw/terminal/core/contracts/TaskContracts.kt`
- `tests/test_cross_language_runtime_callers.py`

Shared vectors must cover IDs/idempotency, state transitions, dependencies,
risk/failure/policy, evidence, checkpoint events, memory consent/provenance,
errors, cancellation and retry semantics. Unknown critical values fail closed.
Golden fixtures are test data, not a third runtime.

## Phase 13 source inventory already present

Composition/Brain:
`DwCoreRuntime.kt`, `BrainConversationEngine.kt`, `BrainObjectiveEngine.kt`,
`BrainStateReconciler.kt`, `BrainControlCycle.kt`,
`BrainEngineeringEngine.kt`, `BrainReasoningEngine.kt`,
`BrainMediaProcessor.kt`, `BrainSnapshotCodec.kt`, `BrainLanguage.kt`,
`BrainLogic.kt`, `BrainNaturalReplies.kt`, `BrainNeuralWriter.kt`,
`BrainTextRelations.kt`, `AndroidSafeBootstrapPolicy.kt`,
`CodeTaskContract.kt`, `LearningEvaluationGate.kt`, `MediaEvidenceManifest.kt`,
`NativeCodingEngine.kt`, `NativeCognitiveEngine.kt`, `NativeSelfModel.kt`,
`UnifiedBrainCapabilityCoverage.kt`.

Contracts/policy/planning/execution/evidence/recovery:
`TaskContracts.kt`, `CapabilityPolicy.kt`, `TaskPlanner.kt`,
`BoundedExecutor.kt`, `EvidenceVerifier.kt`, `RecoveryCoordinator.kt`.

Persistence/inference/knowledge/media:
`AndroidCoreCrypto.kt`, `LocalConversationMemory.kt`,
`AndroidMemorySyncOutbox.kt`, `EncryptedKnowledgeBackup.kt`,
`KnowledgeJournalIntegrity.kt`, `LocalInferenceProvider.kt`,
`LlamaCppInferenceProvider.kt`, `LocalModelManager.kt`,
`BuiltinDomainKnowledge.kt`, `OfflineSpeechCapture.kt`.

Engineering/sandbox/operations:
`AuthorizedPatchPipeline.kt`, `IsolatedJavaScriptPatchValidators.kt`,
`AlgorithmSandboxClient.kt`, `AlgorithmSandboxService.kt`,
`RestrictedAlgorithmSandbox.kt`, `AndroidResourceMonitor.kt`,
`GitHubReadOnlyAdapter.kt`, `OwnerWorkspaceGrantManager.kt`.

All are source inventory only. Exact callers, binding, lifecycle, persistence,
build status and device acceptance must be checked on the Phase 13 head.

## Anti-duplication gate

Before changing Kotlin, identify the current class owner and caller in
`DwCoreRuntime.kt`. Fix missing bindings at the existing composition root.
Do not add a second Brain, ObjectiveEngine, Planner, Ledger, Executor,
Validator, MemoryStore or RecoveryCoordinator. Keep Terminal as the only
communication interface.
