# DW System Integration Map

## Purpose

**Current source baseline:** 2026-12-31. See [Repository-Wide Audit](DW_REPOSITORY_AUDIT_2026-12-31.md) and [DW Model Catalog](DW_MODEL_CATALOG.md) for the complete capability and model status matrix.

DW is one system with specialist modules, not a collection of independent
engines. Python and Android are separate platform runtimes, each with one
composition root. Python is the active implementation path; Android is Phase 13.

## Composition roots

| Platform | Composition root | Control plane |
|---|---|---|
| Python | `dw_engine/runtime.py` | `dw_engine/brain/controller.py` |
| Android | `android/app/src/main/java/id/dw/terminal/core/DwCoreRuntime.kt` | Existing Kotlin Brain modules |

## Canonical flow

Request → Brain/Policy → Objective/Plan → Task Ledger → Executor → Validator
→ Evidence → Memory/Checkpoint → Response.

## State ownership

| Domain | Python owner | Android owner |
|---|---|---|
| Objective | `dw_engine/brain/objectives.py` | `core/brain/BrainObjectiveEngine.kt` |
| Brain state | `dw_engine/brain/state.py` | `core/brain/BrainStateReconciler.kt` |
| Task state | `dw_engine/task_ledger.py` | Persisted task state in `DwCoreRuntime.kt` |
| Engineering journal | `dw_engine/memory.py` / `engineering_memory.py` | Core journal in `DwCoreRuntime.kt` |
| Knowledge | `dw_engine/knowledge.py` | CoreStore in `DwCoreRuntime.kt` |
| Conversation context | `dw_engine/conversation.py` | `core/memory/LocalConversationMemory.kt` |
| Recovery decisions | `dw_engine/recovery.py` | `core/recovery/RecoveryCoordinator.kt` |

These are logical owners, not shared database files. No runtime may create a
second owner for the same state domain.

## Integration rules

1. Audit source and actual callers before changing code.
2. If a capability exists but is not bound, repair the existing binding.
3. If source is broken, fix the source module.
4. Add a new module only for a demonstrated missing capability.
5. Every implementation must be wired to its composition root and tested via
   an integration path.
6. Python and Kotlin use shared versioned contracts and golden fixtures.
7. File presence, capability registration, or isolated unit tests do not prove
   runtime reachability.
8. Proposal is not execution; queued is not completed; completion needs evidence.
9. Terminal remains the sole user-facing communication surface.
10. No paid or implicit external inference fallback.

## Phase 1 cognitive sub-phase integration

The four cognitive development tracks are subordinate backlog items under Phase 1; they are not official numbered phases and do not modify `roadmap_execution.json`, accepted-phase state, or the active Phase 7 pointer.

| Track | Status | Existing owners | Required integration path |
|---|---|---|---|
| 1.A Semantic request understanding | PR #324 + Owner-grounded cross-turn entity resolution PR #345 merged; acceptance pending | `dw_engine/intent.py`, `dw_engine/conversation.py`, `dw_engine/brain/controller.py` | Terminal → ConversationEngine → UnifiedBrain; unique Owner-named referents resolve, assistant suggestions are excluded, and multiple candidates require clarification. Heuristic confidence is not calibrated. |
| 1.B Conversation state and context | PR #325, #342, #343, #344 merged; context-budget metrics PR #348 pending CI | `dw_engine/conversation.py`, `dw_engine/terminal_runner.py`, `dw_engine/response_quality.py` | Preserve owner-grounded turn state, topic, decisions, constraints, compaction authority, and resume consistency in the existing mailbox owner. |
| 1.C Hybrid semantic memory | PR #338 retrieval hardening and PR #347 session-pair isolation regressions merged; formal quality/resource acceptance pending | `dw_engine/knowledge_retrieval.py`, `dw_engine/semantic_embeddings.py`, `dw_engine/terminal_runner.py`, `dw_engine/conversation.py` | Deterministic default; optional local-cache-only neural reranking; lazy model load; privacy-safe selected-evidence metadata and retrieval-mode/fallback traces. Still requires approved representative relevance labels, quality thresholds, installation isolation, and target-runtime resource validation. |
| 1.D Multi-step reasoning and answer verification | PRs #335/#339 and conservative sentence-level completeness PR #346 merged; acceptance pending and gated by 1.C; PR #349 evidence-host regressions pending CI | `dw_engine/reasoning.py`, `dw_engine/problem_analysis.py`, `dw_engine/response_quality.py`, `dw_engine/research_verifier.py`, `dw_engine/conversation.py`, `dw_engine/brain/controller.py` | Completeness uses sentence-level matched-token evidence and bounded retry. Contradiction requires disjoint two-sided source IDs across normalized hosts; this is model-assisted evidence assessment, not proof of truth. General semantic entailment and calibrated uncertainty remain unproven. |

Every implementation must reuse the existing owners and integrate through ConversationEngine and UnifiedBrain. Add no duplicate Brain, conversation, memory, planner, or validator. Dynamic tool orchestration, task execution, and continuous learning remain governed by Phases 2/7, 4/7, and 9 respectively. Local semantic retrieval must not introduce paid services or implicit provider fallback. The canonical detailed acceptance criteria remain in [DW Engine-Aligned Roadmap Map](DW_ENGINE_ROADMAP_MAP.md).

## Specialist domains

The authoritative file inventory and phase ownership are in
`docs/DW_ENGINE_ROADMAP_MAP.md`. Key Python modules:
- Conversation/inference: `llm_provider.py`, `dw_engine/inference.py`,
  `dw_engine/conversation.py`.
- Brain: `dw_engine/brain/`.
- Repository/coding: `dw_engine/repository_audit.py`, `dw_engine/graph.py`,
  `dw_engine/search.py`, `local_coding_engine.py`.
- Task lifecycle: `dw_engine/planning.py`, `task_ledger.py`,
  `execution.py`, `validation.py`, `recovery.py`.
- Memory/knowledge: `dw_engine/memory.py`, `knowledge.py`,
  `knowledge_retrieval.py`, `memory_sync.py`.
- Media: `dw_engine/media.py`.
- Research: `dw_engine/research_agent.py`, `research_verifier.py`.
- Deterministic specialist capabilities: `dw_engine/mechanical_calculations.py`, `dw_engine/market_analysis.py`, `dw_engine/architecture_analysis.py`, `dw_engine/algorithm_verification.py`, and `dw_engine/sql_migration_review.py`.
- Provider adapters: `dw_engine/inference.py`, `llm_provider.py`, `inferway_provider.py`; local loopback is default and Inferway requires explicit selection.

## Latest integrated capability expansion

PR #309 (merged to `main` at `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5`) adds two deterministic handlers to the existing Unified Brain registry:

- `mechanical_engineering/analyze_problem`: force, stress, kinetic energy, pressure, and power calculations with finite-value and SI input checks.
- `historical_market_analysis/analyze_problem`: descriptive statistics over caller-provided historical prices; read-only and no trading/exchange access.

Both use the existing fail-closed `analyze_problem` authorization operation. No new permission, second memory owner, or external dependency was added. Tests cover direct invocation and calls through Unified Brain.

## Honest limits

- Capability health measures handler binding, not every external service.
- TaskLedger records lifecycle; it does not execute tasks.
- EngineeringMemory is a journal, not a task ledger.
- Python tests prove Python behavior; Kotlin tests prove Kotlin behavior.
- Android build/CI does not prove physical Vivo Y16 behavior.
- Android has llama.cpp Kotlin/C++/JNI/CMake source, but Gradle native build wiring and `DwCoreRuntime` provider binding remain missing; see [Android llama.cpp status](android-llama-cpp-integration.md).
- Cloudflare/Phase 10 are optional adapters, not Core dependencies.


## Runtime request execution composition

`Runtime.execute_request()` is the deterministic composition entry point for a
bounded patch request. It delegates ordering to the existing planner, registers
and advances each task through the existing TaskLedger, calls the existing
task-scoped executor, runs the aggregate quality gate, and binds completion to
a SHA-256 reference for an append-only task-evidence event. Repeated completed
requests are idempotent and are not replayed. Running, blocked, failed, or
approval-pending tasks are not silently restarted; later work remains queued
when an earlier task has not completed. This API does not itself generate model
patches or authorize self-modification; the existing executor and owner policy
remain authoritative.

The Runtime integration test also reads the completed task through the
UnifiedBrain `task_lifecycle` capability and verifies the same engineering
journal through `engineering_memory`. This proves shared state ownership and
binding, not yet a Terminal-triggered autonomous write path.

## Phase 7 integration acceptance

The Phase 7 integration report must enumerate every registered Brain capability
and its declared, bound, and unbound operations. Capability registration alone
does not count as runtime reachability. Unavailable optional capabilities are
reported as unavailable, not as successful bindings.

The report also exposes the canonical Python state-owner map. The ownership
map is descriptive evidence and must remain aligned with the actual state
implementations. Runtime acceptance must invoke representative handlers through
UnifiedBrain, then verify task/journal continuity and fail-closed recovery after
a Runtime restart.

The three acceptance pillars are:
1. Core composition: specialist components are visible through one Runtime and
   one Brain control plane, with explicit gated activation boundaries.
2. Brain orchestration: registered capabilities expose accurate operation
   binding status, and representative operations are invoked through Brain.
3. Lifecycle integrity: task state, journal/checkpoint state, validation
   evidence, and recovery remain consistent across restart.


## Brain capability routing and startup recovery

Terminal natural-language requests may select only explicitly recognized,
read-only specialist routes. The Brain verifies registry availability, declared
operation, live handler binding, and operation policy before invocation.
Unrecognized requests remain ordinary conversation; write, training, GitHub
mutation, deployment, and other owner-gated operations are never inferred as
automatic actions from free-form text. The Owner has separately authorized a
narrow Phase 7 route for an explicit coding command in an authenticated Owner
session through the existing OwnerPolicy and `Runtime.execute_request()`, with
result persistence through a PR. That route is not implemented yet; this does
not authorize arbitrary free-text writes, auto-merge, or deployment.

TerminalResponder performs fail-closed stale-task recovery when a runtime-backed
Terminal session starts. Hosted one-shot execution restores the durable task
snapshot first, then uses the same Runtime recovery contract. Recovery marks
interrupted work failed/blocked; it never silently replays it.
