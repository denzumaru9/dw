# DW System Integration Map

## Purpose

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

## Honest limits

- Capability health measures handler binding, not every external service.
- TaskLedger records lifecycle; it does not execute tasks.
- EngineeringMemory is a journal, not a task ledger.
- Python tests prove Python behavior; Kotlin tests prove Kotlin behavior.
- Android build/CI does not prove physical Vivo Y16 behavior.
- Cloudflare/Phase 10 are optional adapters, not Core dependencies.
