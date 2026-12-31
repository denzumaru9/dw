# DW Phone-First Architecture — Phase 13

**Status:** planned Android platform implementation; not active Phase 7 scope.  
**Decision:** Android is separated from Python engine development and placed
in Phase 13.  
**Source baseline:** `main` at `792c48909500ad0c8b92e2478ee174b5d9323411`.

## Product/runtime boundary

Python is the active Python runtime implementation:
- Composition root: `dw_engine/runtime.py`.
- Control plane: `dw_engine/brain/controller.py`.

Android is a separate Kotlin runtime:
- Composition root: `android/app/src/main/java/id/dw/terminal/core/DwCoreRuntime.kt`.
- Platform modules live under `android/app/src/main/java/id/dw/terminal/core/`.

Android is scheduled for Phase 13 after Python integration and shared contract
acceptance. It is not a Phase 7 dependency. Terminal remains the only user-facing
communication interface; do not add a second chat/Terminal.

GitHub is source control and CI. Cloudflare and ChatGPT ↔ DW are optional
adapters. No paid runtime or external inference fallback is assumed.

## Existing Android source inventory

The audited tree already contains Kotlin Core source:
- Brain: `BrainConversationEngine.kt`, `BrainObjectiveEngine.kt`,
  `BrainStateReconciler.kt`, `BrainControlCycle.kt`,
  `BrainEngineeringEngine.kt`, `BrainReasoningEngine.kt`,
  `BrainMediaProcessor.kt`, `BrainSnapshotCodec.kt`, `BrainLanguage.kt`,
  `BrainLogic.kt`, `BrainNaturalReplies.kt`, `BrainNeuralWriter.kt`,
  `BrainTextRelations.kt`, `AndroidSafeBootstrapPolicy.kt`,
  `CodeTaskContract.kt`, `LearningEvaluationGate.kt`, `MediaEvidenceManifest.kt`,
  `NativeCodingEngine.kt`, `NativeCognitiveEngine.kt`, `NativeSelfModel.kt`.
- Runtime/contracts/policy: `DwCoreRuntime.kt`, `TaskContracts.kt`,
  `CapabilityPolicy.kt`.
- Planning/execution/evidence/recovery: `TaskPlanner.kt`,
  `BoundedExecutor.kt`, `EvidenceVerifier.kt`, `RecoveryCoordinator.kt`.
- Persistence/inference: `AndroidCoreCrypto.kt`, `LocalConversationMemory.kt`,
  `AndroidMemorySyncOutbox.kt`, `EncryptedKnowledgeBackup.kt`,
  `KnowledgeJournalIntegrity.kt`, `MemorySyncContract.kt`, `LocalInferenceProvider.kt`,
  `LlamaCppInferenceProvider.kt`, `LocalModelManager.kt`.
- Knowledge/media: `BuiltinDomainKnowledge.kt`, `OfflineSpeechCapture.kt`.
- Engineering/sandbox: `AuthorizedPatchPipeline.kt`,
  `IsolatedJavaScriptPatchValidators.kt`, `AlgorithmSandboxClient.kt`,
  `AlgorithmSandboxService.kt`, `RestrictedAlgorithmSandbox.kt`.
- Operations: `AndroidResourceMonitor.kt`, `GitHubReadOnlyAdapter.kt`,
  `OwnerWorkspaceGrantManager.kt`.

Source presence does not prove runtime composition, policy binding, durable
recovery, local model inference, or Vivo Y16 acceptance.

## Phase 13 implementation sequence

1. Audit live callers and state owners in the existing Kotlin tree.
2. Preserve one composition root and one state owner per domain.
3. Integrate existing Brain, policy, planner, executor, validator, evidence,
   persistence and recovery modules.
4. Align Kotlin behavior with Phase 12 shared golden fixtures.
5. Keep Terminal as the only communication interface.
6. Prove offline deterministic request-to-response and restart recovery.
7. Integrate local inference only if its existing adapter is actually bound
   and passes device resource/cancellation constraints.
8. Run the prepared campaign in `docs/PHASE13_VIVO_Y16_DEVICE_ACCEPTANCE.md` on the final Vivo Y16 candidate.
9. Validate signed updater only with Owner signing identity and explicit release
   authorization.

## Device constraints

The previously reported Vivo Y16 snapshot was Android 12/API 31, 8 CPU cores,
about 3.72 GB RAM, 256 MB heap class, about 1.21 GB available RAM and about
2.05 GB free app storage. These are historical snapshots, not guarantees.

Preflight actual memory/storage; bound model/context/output/threads/concurrency;
never auto-download/load a model; keep long tasks visible and cancellable;
persist before yielding; never replay unknown side effects. CI/emulator/build
does not replace physical-device acceptance.

## Non-goals

Do not port every Python file mechanically. Do not create a Kotlin engine when
an existing class already owns that capability. Do not duplicate Terminal,
state owners, or Core composition. Do not make Android a dependency for Python
runtime development.
