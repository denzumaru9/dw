# Python DW → Android/Kotlin module map

**Baseline:** `main` at `f71368c9bc1a4763d350a4e2f9c9110703b82119`  
**Audit date:** 2026-12-28  
**Purpose:** implementation map for the Phone-First target, not a declaration that the Kotlin modules already exist.

## Reuse / adapt / replace matrix

| Python source | Responsibility already represented in DW | Android/Kotlin destination | Strategy / current evidence |
|---|---|---|---|
| `dw_engine/runtime.py` | Composition root and runtime wiring | `DwRuntime`, `DwRuntimeGraph` | **Port/adapt.** Keep contracts and dependency graph; use Android lifecycle, dependency injection, and process ownership. No Kotlin Core host exists on current main. |
| `dw_engine/brain/controller.py`, `brain/orchestration.py`, `brain/state.py`, `brain/objectives.py` | Unified Brain, goals, state transitions | `brain/DwBrainCoordinator.kt`, `GoalGraph.kt`, `BrainState.kt` | **Port.** Keep state names and transition semantics. Add deterministic cross-language fixtures. |
| `dw_engine/brain/registry.py`, `brain/governance.py`, `identity.py` | Capability registry, owner identity, policy/governance | `security/OwnerIdentity.kt`, `policy/CapabilityRegistry.kt`, `PolicyGate.kt` | **Port/adapt.** Android Keystore and explicit permission checks replace desktop/Python assumptions. Never expose arbitrary shell. |
| `dw_engine/planning.py`, `goals.py`, `graph.py`, `intent.py`, `reasoning.py` | Intent, plan graph, dependency ordering | `planning/IntentRouter.kt`, `TaskPlanner.kt`, `TaskGraph.kt` | **Port deterministic rules; adapt model-backed reasoning** behind a provider-neutral interface. |
| `dw_engine/execution.py`, `pipeline.py`, `workflow.py`, `runner.py` | Bounded task execution and lifecycle | `execution/TaskExecutor.kt`, `TaskLifecycle.kt` | **Port/adapt.** Android WorkManager for deferred work; foreground service for visible long tasks. No direct Python subprocess reuse. |
| `dw_engine/validation.py`, `quality.py`, `language_validation.py` | Validation and quality checks | `validation/TaskValidator.kt`, `EvidenceVerifier.kt` | **Port rules and test vectors.** Use Android-safe file/process adapters; do not claim a check passed if it was not run. |
| `dw_engine/task_ledger.py`, `recovery.py`, `workflow_memory.py` | Durable lifecycle, retries, checkpoints, recovery | `storage/TaskLedgerDao.kt`, `recovery/RecoveryCoordinator.kt` | **Reimplement on Room/SQLite.** Preserve idempotency, bounded retries, evidence-bound completion, and fail-closed recovery semantics. |
| `dw_engine/memory.py`, `domain_knowledge.py`, `knowledge.py`, `knowledge_retrieval.py` | Engineering journal, knowledge store and retrieval | `memory/MemoryRepository.kt`, `KnowledgeRepository.kt` | **Port/adapt.** Preserve append-only integrity and consent/owner scope. Use Android database transactions and schema migrations. |
| `dw_engine/knowledge_crypto.py`, `knowledge_key.py`, `knowledge_backup.py`, `knowledge_paths.py` | AES-GCM, HKDF, local MEK, encrypted backup | `security/AndroidKeyProvider.kt`, `backup/EncryptedBackup.kt` | **Reimplement platform-specific.** Use Android Keystore-backed key wrapping and vetted crypto APIs; do not copy environment-variable or POSIX permission assumptions. Restore must be tested only on disposable data unless separately authorized. |
| `llm_provider.py`, `dw_engine/inference.py`, `dw_engine/conversation.py` | Provider-neutral model calls, context and conversation | `inference/InferenceProvider.kt`, `LocalLlmAdapter.kt`, `ConversationCoordinator.kt` | **Port interface; replace backend.** Current main Android source has no local inference engine. Native llama.cpp/JNI is a future implementation task, not current capability. |
| `dw_engine/media.py` | PDF/image/audio/video processing interfaces | `media/MediaCapabilityRegistry.kt` plus Android-specific adapters | **Adapt selectively.** Use platform document/content URIs and small-device limits. Python libraries do not run unchanged on Android. |
| `dw_engine/github.py`, `github_memory.py`, `memory_sync*.py` | GitHub integration and optional memory sync | `network/GitHubAdapter.kt`, `sync/MemorySyncClient.kt` | **Port protocol contracts only.** Keep credentials in Android Keystore; network adapters must be optional and retry-safe. |
| `dw_engine/terminal.py`, `terminal_runner.py`, `worker.py` | Terminal mailbox/runner orchestration | `terminal/TerminalApi.kt`, `terminal/OutboxRepository.kt`, `terminal/InboxWorker.kt` | **Partial Android implementation exists.** Current files cover gateway client, encrypted outbox, inbox sync and token vault; they are not a local Core executor. |
| `dw_engine/health.py`, `safe_bootstrap.py` | Health diagnostics and safe startup | `diagnostics/RuntimeHealth.kt`, `startup/SafeBootstrap.kt` | **Port.** Report actual module readiness, not simply app process liveness. |

## Current Android source inventory

Existing on `main`:
- `MainActivity.kt`: Compose Terminal UI, login, gateway chat, device report, logout.
- `TerminalApi.kt`: authenticated HTTPS/WebSocket gateway API.
- `TokenVault.kt`: Android Keystore-backed token storage.
- `TerminalOutbox.kt`: encrypted offline message queue.
- `OutboxFlushWorker.kt`, `TerminalInboxSyncWorker.kt`: WorkManager network retry/sync.
- `DeviceCapabilities.kt`: read-only Android API/ABI/RAM/storage/CPU report.
- Unit and instrumentation tests for API, capabilities, token/outbox storage.

Not present on the audited `main` tree:
- Kotlin DW Core composition root / Unified Brain.
- Kotlin task planner, policy/capability registry, executor, validator, task ledger, or recovery coordinator.
- JNI/C++ llama.cpp runtime, CMake/NDK configuration, GGUF loader, or local inference UI.
- Room database schema for the DW Core task ledger/memory.
- In-app updater was not on the audited baseline; the Phone-First branch adds its first implementation.

## Cross-language contract rules

1. Define language-neutral JSON contracts and version them before porting behavior.
2. Preserve stable task IDs, idempotency keys, lifecycle states, risk classes, approval references, evidence references, and error kinds.
3. Python and Kotlin must consume the same golden fixtures for state transitions and serialization.
4. Unknown fields may be ignored only where the schema explicitly permits it; unknown critical enum values fail closed.
5. Do not synchronize a live SQLite file. Synchronize authenticated, versioned events/records and resolve conflicts deterministically.
6. Python unit tests prove Python behavior only. Kotlin unit tests prove Kotlin behavior only. Cross-language parity requires shared fixtures; physical-device acceptance requires the Vivo Y16.
7. Keep the existing Phase 10 bridge optional and separate from local Core execution.

## Recommended Kotlin package layout

```text
id.dw.core
  contracts/
  runtime/
  brain/
  planning/
  policy/
  execution/
  validation/
  recovery/
  storage/
  memory/
  inference/
  media/
  sync/
  diagnostics/
id.dw.terminal
  ui/
  terminal/
  updater/
id.dw.android
  lifecycle/
  permissions/
  keystore/
  workers/
  foreground/
```

This package layout is a proposed destination; do not create empty modules merely to make the tree look complete. Implement each module with tests and evidence when its dependency is ready.


## Phase 7 working-branch implementation snapshot

The original source inventory above is the audited `main` baseline. The current Phone-First working branch adds an initial Kotlin control-plane slice:

- `core/contracts/TaskContracts.kt`: stable task states, risk/failure classes, bounded task envelope, transition rules.
- `core/policy/CapabilityPolicy.kt`: explicit registry and fail-closed policy gate.
- `core/planning/TaskPlanner.kt`: bounded sequential `GoalGraph` (up to eight ordered steps); deterministic `/status`, `/help`, `/remember`, `/recall`, and explicit summary/action commands; natural-language requests use a local-only planning proposal parsed into 2–5 cognitive sub-tasks, with deterministic fallback and fixed `inference.local/generate` capability.
- `core/execution/BoundedExecutor.kt`: suspendable registered handlers, cancellation propagation, input/output bounds, and policy gate; no arbitrary shell or process execution.
- `core/validation/EvidenceVerifier.kt`: task-bound SHA-256 evidence verification.
- `core/recovery/RecoveryCoordinator.kt`: bounded, side-effect-aware recovery decisions.
- `core/brain/BrainObjectiveEngine.kt`, `BrainStateReconciler.kt`, `BrainSnapshotCodec.kt`: bounded Kotlin Brain objective/dependency lifecycle, SQLite journal reduction, and versioned snapshot serialization.
- `core/DwCoreRuntime.kt`: Android composition root, SQLite task ledger, encrypted persisted replies/checkpoints, task-bound Brain evidence acceptance, encrypted Brain snapshots (schema v10), and fail-closed restart blocking (not yet Room).
- `core/crypto/AndroidCoreCrypto.kt`: AES-256-GCM using a non-exportable Android Keystore key, per-column/task AAD, versioned ciphertext, no silent key replacement, and fail-closed decryption.
- `core/memory/LocalConversationMemory.kt`: bounded recent-turn prompt context that prioritizes the current request and never exceeds the configured character budget.
- `core/inference/LocalModelManager.kt`: bounded GGUF import, SHA-256 verification, private-storage enforcement, and device preflight.
- `core/inference/LocalInferenceProvider.kt`: provider-neutral inference contract and explicit unavailable fallback implementation.
- `core/inference/LlamaCppInferenceProvider.kt`: JNI adapter with model path/digest verification, bounded CPU configuration, cancellation, and no network fallback.
- `src/main/cpp/CMakeLists.txt` and `llama_jni.cpp`: pinned llama.cpp CPU backend and native token-generation loop. Native build and device execution are not yet proven.
- `PhoneFirstCoreContractsTest.kt`: shared Python/Kotlin golden fixture coverage for lifecycle, policy, bounded executor, goal graph, recovery, evidence, Brain enums, and phone snapshot/planner bounds.
- `androidTest/.../DwCoreRuntimeRecoveryTest.kt`: instrumentation coverage for persisted replies, completed checkpoints, and interrupted-task blocking.

The current working branch encrypts Core user/assistant content, checkpoints, and Brain snapshots at rest using Android Keystore AES-GCM and task-specific AAD. Schema v10 adds bounded snapshot retention and diagnostics that re-verify accepted objective evidence from encrypted checkpoint outputs. The Brain engine is integrated into live task execution, while interrupted tasks remain BLOCKED and are never automatically replayed. Natural-language planning proposes 2–5 sequential cognitive steps but cannot choose capabilities or side effects; all steps use the fixed local inference handler. Shared Brain enums/evidence and planner/snapshot bounds are now represented in the Python/Kotlin golden fixture. This is still partial parity, not parity with all Python modules. The working branch contains a real llama.cpp/JNI integration path, but it must not be described as operational local inference until Android NDK compilation, GGUF load/generation, cancellation, and Vivo Y16 resource acceptance pass. The physical Vivo Y16 and signed updater E2E gates remain open; signed release procedure is documented without creating a signing identity or secret.
