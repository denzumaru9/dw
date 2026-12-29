# Python DW → Android/Kotlin module map

**Baseline:** `main` at `24ca1e48e3cb4cf2eb8354952d072cfed87f8f53`  
**Audit date:** 2026-12-28  
**Purpose:** implementation map for the Phone-First target, not a declaration that the Kotlin modules already exist.

## Reuse / adapt / replace matrix

| Python source | Responsibility already represented in DW | Android/Kotlin destination | Strategy / current evidence |
|---|---|---|---|
| `dw_engine/runtime.py` | Composition root and runtime wiring | `DwRuntime`, `DwRuntimeGraph` | **Port/adapt.** Keep contracts and dependency graph; use Android lifecycle, dependency injection, and process ownership. No Kotlin Core host exists on current main. |
| `dw_engine/brain/controller.py`, `brain/orchestration.py`, `brain/state.py`, `brain/objectives.py` | Unified Brain, goals, state transitions | `brain/BrainConversationEngine.kt`, `brain/BrainObjectiveEngine.kt`, `brain/BrainStateReconciler.kt`, `brain/BrainEngineeringEngine.kt` | **Integrated partial port on Phase 7 branch.** Deterministic intent/clarification, objective lifecycle and snapshots, source engineering, static repository analysis, SQL review, deterministic engineering planning, and live coordinator diagnostics are wired into `DwCoreRuntime`; generated patch proposals are disabled. global Python UnifiedBrain orchestration and full task decomposition parity remain open. |
| `dw_engine/brain/registry.py`, `brain/governance.py`, `identity.py` | Capability registry, owner identity, policy/governance | `security/OwnerIdentity.kt`, `policy/CapabilityRegistry.kt`, `PolicyGate.kt` | **Port/adapt.** Android Keystore and explicit permission checks replace desktop/Python assumptions. Never expose arbitrary shell. |
| `dw_engine/planning.py`, `goals.py`, `graph.py`, `intent.py`, `reasoning.py` | Intent, plan graph, dependency ordering and reasoning protocols | `planning/TaskPlanner.kt`, `brain/BrainConversationEngine.kt`, `planning/GoalGraph` | **Partial deterministic port.** Intent classification is shared between Brain and TaskPlanner; bounded DAG steps support multiple prerequisite edges. Code requests route to a deterministic Brain engineering plan; /ask-local is a deterministic Brain conversation alias; /plan uses bounded deterministic planning; repository, architecture, SQL, algorithm-readiness and knowledge-import routes use existing Core execution/policy gates. Full structured problem analysis and global Brain objective planning remain outstanding. |
| `dw_engine/execution.py`, `pipeline.py`, `workflow.py`, `runner.py` | Bounded task execution and lifecycle | `execution/TaskExecutor.kt`, `TaskLifecycle.kt` | **Port/adapt.** Android WorkManager for deferred work; foreground service for visible long tasks. No direct Python subprocess reuse. |
| `dw_engine/validation.py`, `quality.py`, `language_validation.py` | Validation and quality checks | `validation/TaskValidator.kt`, `EvidenceVerifier.kt`, `brain/BrainEngineeringEngine.kt` | **Partial port.** Task-bound evidence verification remains the completion gate; source review and PostgreSQL migration heuristics are read-only. Arbitrary algorithm execution remains blocked until a real isolated sandbox exists. |
| `dw_engine/task_ledger.py`, `recovery.py`, `workflow_memory.py` | Durable lifecycle, retries, checkpoints, recovery | `storage/TaskLedgerDao.kt`, `recovery/RecoveryCoordinator.kt` | **Reimplement on Room/SQLite.** Preserve idempotency, bounded retries, evidence-bound completion, and fail-closed recovery semantics. |
| `dw_engine/memory.py`, `domain_knowledge.py`, `knowledge.py`, `knowledge_retrieval.py` | Engineering journal, curated domain references, owner knowledge and retrieval | `knowledge/BuiltinDomainKnowledge.kt`, `memory/LocalConversationMemory.kt`, `DwCoreRuntime.CoreStore`, `brain/BrainEngineeringEngine.kt` | **Partial port on Phase 7 branch.** Curated domain knowledge, encrypted Owner notes, relevance-ranked retrieval, and Owner-selected source/document import into the existing encrypted CoreStore are integrated. Imported technical documents are chunked and retrieved through the same memory path; full Python technical-knowledge database schema/ranking and engineering journal parity remain outstanding. |
| `dw_engine/knowledge_crypto.py`, `knowledge_key.py`, `knowledge_backup.py`, `knowledge_paths.py` | AES-GCM, HKDF, local MEK, encrypted backup | `security/AndroidKeyProvider.kt`, `backup/EncryptedBackup.kt` | **Reimplement platform-specific.** Use Android Keystore-backed key wrapping and vetted crypto APIs; do not copy environment-variable or POSIX permission assumptions. Restore must be tested only on disposable data unless separately authorized. |
| `llm_provider.py`, `dw_engine/inference.py`, `dw_engine/conversation.py` | Optional provider inference and conversation context | `brain/BrainConversationEngine.kt`, `memory/LocalConversationMemory.kt`, `inference/LocalInferenceProvider.kt`, `inference/LlamaCppInferenceProvider.kt` | **Split by responsibility.** Android Core/Brain is the sole request path. The Qwen/llama.cpp adapter is disconnected from the runtime, absent from the capability registry and UI, and not part of Phone-First execution. Legacy provider source files may remain in the repository but are not instantiated or callable by Core. |
| `dw_engine/media.py` | PDF/image/audio/video processing interfaces | `brain/BrainMediaProcessor.kt` and Android content-URI adapters | **Partial local media port.** Bundled on-device OCR processes selected images, PDF pages and sampled video frames, then routes extracted text into Core summarization. This is OCR, not visual semantics. Offline audio transcription/ASR remains unavailable; no cloud fallback is used. |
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

## Current branch additions for engineering and media

The Phone-First branch additionally contains:
- `brain/BrainEngineeringEngine.kt`: bounded static source review, source-bundle repository audit, lexical import/dependency analysis, cycle reporting, per-file digests, PostgreSQL migration risk checks, code-block extraction, encrypted technical-knowledge chunking, and explicit algorithm-sandbox refusal. The old patch-anchor validator is retained as disconnected source code and is not exposed as a generation capability.
- `brain/BrainMediaProcessor.kt`: bundled on-device OCR for images, PDF and sampled video frames. Audio ASR and general image/video semantic understanding are not implemented.
- `OfflineCoreActivity.kt`: explicit owner file pickers for source audit/knowledge import and media OCR; selected files remain local.
- `brain.coordinator`: live diagnostics and registry-backed capability inventory.
- Qwen-backed `inference.local/generate` was removed from the Android executor and capability registry. Coding requests now receive deterministic engineering plans; static review and source analysis remain available.

These are source integrations only. No Kotlin/Gradle/NDK build or Android acceptance has been run on the latest head. The audited `main` baseline remains unchanged.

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
- `core/planning/TaskPlanner.kt`: bounded sequential `GoalGraph` (up to eight ordered steps); deterministic `/status`, `/help`, `/remember`, `/recall`, `/summarize-and-actions`, `/diagnose`, and `/structure-feedback`; ordinary natural-language requests route to `brain.conversation/reply` with `requiresInference=false`.
- `core/execution/BoundedExecutor.kt`: suspendable registered handlers, cancellation propagation, input/output bounds, and policy gate; no arbitrary shell or process execution.
- `core/validation/EvidenceVerifier.kt`: task-bound SHA-256 evidence verification.
- `core/recovery/RecoveryCoordinator.kt`: bounded, side-effect-aware recovery decisions.
- `core/brain/BrainObjectiveEngine.kt`, `BrainStateReconciler.kt`, `BrainSnapshotCodec.kt`: bounded Kotlin Brain objective/dependency lifecycle, SQLite journal reduction, and versioned snapshot serialization.
- `core/DwCoreRuntime.kt`: Android composition root, SQLite task ledger, encrypted persisted replies/checkpoints, task-bound Brain evidence acceptance, encrypted Brain snapshots (schema v10), and fail-closed restart blocking (not yet Room).
- `core/crypto/AndroidCoreCrypto.kt`: AES-256-GCM using a non-exportable Android Keystore key, per-column/task AAD, versioned ciphertext, no silent key replacement, and fail-closed decryption.
- `core/memory/LocalConversationMemory.kt`: bounded recent-turn context used by Brain reference resolution and used only for bounded Brain conversation context; context never exceeds the configured character budget.
- `core/inference/LocalModelManager.kt`: legacy bounded GGUF importer retained as disconnected source; not exposed by the Core UI or runtime.
- `core/inference/LocalInferenceProvider.kt`: legacy provider-neutral contract; no active Core binding.
- `core/inference/LlamaCppInferenceProvider.kt`: legacy JNI adapter source; not instantiated by Core and not built into the Android APK.
- `src/main/cpp/CMakeLists.txt` and `llama_jni.cpp`: legacy llama.cpp source retained for reference; Gradle no longer configures NDK/CMake, so these files are not packaged or executed.
- `PhoneFirstCoreContractsTest.kt`: shared Python/Kotlin golden fixture coverage for lifecycle, policy, bounded executor, goal graph, recovery, evidence, Brain enums, and phone snapshot/planner bounds.
- `androidTest/.../DwCoreRuntimeRecoveryTest.kt`: instrumentation coverage for persisted replies, completed checkpoints, and interrupted-task blocking.

The current working branch encrypts Core user/assistant content, checkpoints, and Brain snapshots at rest using Android Keystore AES-GCM and task-specific AAD. Schema v10 adds bounded snapshot retention and diagnostics that re-verify accepted objective evidence from encrypted checkpoint outputs. The Brain engine is integrated into live task execution, while interrupted tasks remain BLOCKED and are never automatically replayed. Ordinary natural-language requests now use deterministic Core Brain conversation and do not dispatch to the local model. Ten curated domain-knowledge groups, deterministic intent classification, evidence-led failure diagnosis, and relevance-ranked encrypted Owner-note retrieval are integrated. Model-backed planning helpers and runtime provider wiring have been removed from the Android execution path. This is still partial parity, not parity with all Python modules. Legacy llama.cpp/JNI source and native build configuration remain in the repository but are disconnected from the Core runtime and UI; they are not an active Android capability. The physical Vivo Y16 and signed updater E2E gates remain open; signed release procedure is documented without creating a signing identity or secret.


## Phase 7 branch integration update — 2026-12-28

The following implementation is now present on `feature/phase7-phone-first-core` (PR #232):

- `brain/BrainConversationEngine.kt`: deterministic message understanding, intent classification with bounded confidence, greeting/identity/capability handling, prior-turn reference lookup, knowledge-grounded answers, and explicit clarification when local knowledge is insufficient. It also ports the intent distinctions from `dw_engine/intent.py`: conversation/review vs explicit code request vs ambiguous target; Android coding execution is not claimed as integrated.
- `brain/BrainReasoningEngine.kt`: deterministic evidence-led failure classification and diagnostic feedback structuring/redaction ported from `dw_engine/reasoning.py`; exposed through `/diagnose` and `/structure-feedback` commands.
- `knowledge/BuiltinDomainKnowledge.kt`: Android port of all ten curated domain groups in `dw_engine/domain_knowledge.py`, including PostgreSQL, orchestration, system architecture, algorithm design, data structures, correctness/complexity, software engineering, learning, testing/debugging, and debugging methodology. Retrieval is deterministic, ranked, and size-bounded.
- `planning/TaskPlanner.kt`: ordinary natural-language messages route to `brain.conversation/reply` with `requiresInference=false`. `/summarize-and-actions` routes to a deterministic extractive summary/action capability; it no longer requires two Qwen generations. `/diagnose` and `/structure-feedback` route to the deterministic Brain reasoning capability.
- `policy/CapabilityPolicy.kt` and `DwCoreRuntime.kt`: the Brain conversation capability is explicitly registered, bound, and executed through the same policy gate, bounded executor, task ledger, objective lifecycle, and evidence verification as other Core capabilities.
- Local owner notes are retrieved by bounded token matches and recent completed turns are available for simple context references. Qwen/llama.cpp is no longer an implicit route for ordinary conversation.

This is an implementation record, not an acceptance claim. The new Kotlin modules, Python/Kotlin parity, APK, JNI and Vivo Y16 behavior remain pending the consolidated validation stage. The deterministic conversation engine is deliberately bounded: it answers supported intents and retrieved domains; it must request clarification rather than invent knowledge for unsupported requests. Full UnifiedBrain parity, richer compositional reasoning, and broader capability integration remain implementation work.

## Phase 7 parity update — 2026-12-29

| Python reference | Android port | Parity status |
|---|---|---|
| `dw_engine.brain.orchestration.CapabilityOrchestrator` | `BoundedExecutor.healthReport`, Core policy and explicit handler registry | Handler binding health and allowlist parity; no arbitrary handler execution |
| `dw_engine.brain.controller.UnifiedBrain.run_cycle` | `BrainControlCycle`, `/brain-cycle` | Bounded observe/reconcile/decide/journal tick; no automatic task launch |
| `dw_engine.brain.controller.UnifiedBrain._analyze_structured_problem` | `BrainControlCycle.analyzeRequirements` | Dependency ordering, missing dependencies, conflicts, completed IDs; text-relation extraction remains partial |
| `dw_engine.brain.state.GlobalStateReconciler` | `BrainStateReconciler` | Event-kind mapping aligned exactly; Kotlin keeps Android-only terminal counters as presentation extensions |
| `dw_engine.knowledge.KnowledgeStore` | CoreStore knowledge schema v11 | Consent, owner scope, retention, provenance, source version, confidence, content digest and encrypted metadata ported with phone-specific capacity limits |
| `dw_engine.knowledge_retrieval.retrieve_technical_knowledge` | `CoreStore.searchKnowledgeRelevant` | Authenticated metadata/content, expiry/consent filtering, token relevance and recency ranking; domain expansion and full 5,000-row Python capacity are not ported |
| Python arbitrary-source algorithm validation | Rhino ES6 inside Android isolated UID service | Restricted JS-only source evaluation, no host objects, instruction and wall-time budgets; not a native compiler or multi-language runtime |

This table distinguishes source integration from test acceptance. Kotlin/Android behavior remains pending current-head CI, emulator and Owner-device validation.
