# Documentation Synchronization Record — 2027-01-01

## Baseline

- Repository: `denzumaru9/dw`
- Baseline commit containing Phase 1 cognitive sub-phases: `69744cf63fe5aec7af6f25cfb92fb92281a1f975` (PR #322)
- Scope: documentation alignment only; no runtime or roadmap execution metadata changes.

## Canonical ownership

- `ROADMAP.txt` remains the canonical roadmap source.
- `roadmap_execution.json` remains the execution authority.
- `docs/DW_ENGINE_ROADMAP_MAP.md` is the detailed phase/module/acceptance map.
- `docs/DW_SYSTEM_INTEGRATION_MAP.md` explains composition roots, state owners, and integration paths.
- `README.md` provides the high-level execution priorities and links to the detailed maps.
- `docs/DW_REPOSITORY_AUDIT_2026-12-31.md` is a historical snapshot and must not be rewritten as if it had been audited on 2027-01-01.

## Phase 1 cognitive sub-phases

The four backlog tracks are:
1. 1.A — Semantic Request Understanding.
2. 1.B — Conversation State and Context Management.
3. 1.C — Hybrid Semantic Memory Retrieval.
4. 1.D — Multi-Step Reasoning and Answer Verification.

They remain subordinate to Phase 1. They do not create new official roadmap phases, reopen Phase 1 implementation, alter accepted phases, change the implementation queue, or move the active Phase 7 pointer.

## Synchronization changes in this batch

- README execution priorities now name all four sub-phases and link to the detailed integration maps.
- System Integration Map now maps each sub-phase to its existing owner modules, the integration path, and the boundaries against duplicate engines or unauthorized scope expansion.
- Engine-Aligned Roadmap Map and ROADMAP remain the detailed canonical descriptions from PR #322.
- The historical repository audit is retained unchanged; this record provides the later synchronization delta rather than falsifying its audit date.

## Validation boundary

Documentation consistency can be checked structurally. It does not establish that any 1.A–1.D runtime capability has been implemented or accepted. Each sub-phase still requires source/caller audit, integrated implementation, unit and integration tests, regression coverage, and relevant Terminal acceptance. CI results are reported separately against the exact commit; a workflow failure in an unrelated provider acceptance is not a documentation pass or failure.


## Runtime implementation status update — PR #325 and active 1.C work

- 1.A Semantic Request Understanding: implemented and merged in PR #324 at `e57a413ae9e0908b1e41247889520831e03e3eac`; request confidence remains heuristic, not calibrated.
- 1.B Conversation State & Context Management: implemented and merged in PR #325 at `912ab714e07c4afc19f74c2a677b8390c6b26206`; state is reconstructed from owner-authored mailbox turns and integrated into ConversationEngine without a second store.
- 1.C Hybrid Memory Retrieval: the PR #328 branch adds optional cache-only multilingual-E5-small neural reranking through FastEmbed/ONNX CPU, integrated into the existing Terminal cross-session retrieval path. Deterministic retrieval remains the default fallback; quality, isolation, latency, CPU and RAM acceptance remain open.
- The PR #325 CI validation bundle passed, including 1,148-test full regression, Terminal Safe Acceptance, full Phase Diagnostics, local inference/memory/task-ledger/recovery acceptance, multi-turn acceptance, live Terminal API end-to-end acceptance, and native CI evidence verification after fixing synthetic PR merge SHA verification.
- No official phase acceptance, accepted-phase metadata, implementation queue, active Phase 7 pointer, provider policy, or deployment state was changed.


## Phase 1.C local neural retrieval implementation — PR branch

- Added optional FastEmbed CPU/ONNX integration for `intfloat/multilingual-e5-small` in the existing cross-session retrieval path.
- The base runtime remains dependency-free for embeddings. The optional dependency is isolated in `requirements-embeddings.txt`.
- Runtime model loading is explicitly opt-in and cache-only (`local_files_only=True`); a missing/corrupt cache or inference error retains deterministic retrieval and never downloads or switches to a hosted provider.
- Added unit coverage for vector validation, query/passage scoring, opt-in behavior, neural paraphrase retrieval, and deterministic fallback.
- Added `docs/PHASE1C_LOCAL_EMBEDDINGS.md` with explicit operator setup and acceptance requirements.
- Sub-phase 1.C remains IN_PROGRESS until benchmark metrics, isolation/conflict/freshness acceptance, and latency/CPU/RAM measurements pass. No model weights or cloud resources are included.
