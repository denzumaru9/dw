# DW Phase 0–9 Engineering Gap Audit

**Audit baseline:** main commit `c8ac0c41eebfdeb1ffdd8044b92f1066b94b14f5` (2026-12-31).

> Current source and model details are maintained in [Repository-Wide Audit](DW_REPOSITORY_AUDIT_2026-12-31.md) and [DW Model Catalog](DW_MODEL_CATALOG.md).  
**Scope:** canonical roadmap, execution metadata, source composition, acceptance tests, CI workflows, and owner-authorization boundaries.  
**This is an implementation audit, not Owner acceptance.** `accepted_phases` remains `[0]`.

## Phase-by-phase result

| Phase | Implementation state | Remaining gap before Owner acceptance |
|---|---|---|
| 0 — Foundation | **COMPLETE; Owner accepted 19/19.** | None in the current record. Reopen only for a regression. |
| 1 — Inference and conversation | **Implementation complete; acceptance pending.** Explicit provider selection, local inference, streaming/cancellation, bounded retries, and long-history compaction are integrated. | Owner manual acceptance; live Inferway remains rate-limited and must pass a fresh live run. |
| 2 — Unified Brain and objectives | **Implementation complete; acceptance pending.** Unified Brain, ObjectiveEngine, capability registry, policy, and Runtime composition are present. | Owner acceptance based on the agreed phase checklist. |
| 3 — Repository and coding intelligence | **Implementation complete; acceptance pending.** DW AST/repository graph, ranked targets, dependency context, and source-bound patch scope are integrated. The dependency ranker uses DW's own graph and a PageRank-style repository-map technique. | Evidence on representative real coding tasks and Owner acceptance. |
| 4 — Planning, execution, validation | **Implementation complete; acceptance pending.** Runtime, TaskLedger, generator, constrained executor, quality/validation, recovery, and evidence lifecycle are connected. | Fresh live model lifecycle evidence after provider rate-limit handling; Owner acceptance. |
| 5 — Memory and knowledge continuity | **Implementation complete; acceptance pending.** TaskLedger, append-only evidence journal, knowledge store, encryption hooks, backup, and sync remain separate state owners. | Owner acceptance and runtime-specific backup/restore evidence. |
| 6 — Multimodal processing | **Implementation complete; acceptance pending.** Local PDF, OCR, STT, TTS, local vision, and video adapters have runtime-dependent readiness reporting. | Each modality requires its own execution acceptance; readiness alone is not modality acceptance. |
| 7 — Python integration and composition root | **IN PROGRESS.** Registered Brain capability operations have bound handlers; PR #309 added the mechanical-engineering and historical-market-analysis bindings. Runtime exposes the execution lifecycle. | Terminal still routes free text through read-only specialist operations. An explicit Owner coding command is not yet connected to `Runtime.execute_request` with persistent PR result delivery. Owner has granted a narrow scope: authenticated Owner session, explicit coding command, existing `OwnerPolicy`, and PR-based persistence only. Free-text auto-write, auto-merge, deployment, and auth/privilege changes remain outside scope. |
| 8 — Security, reliability, operations | **IN PROGRESS.** Fail-closed governance, health reporting, threat model, security baseline, and operations runbook exist. | Branch protection/required checks, a real backup-restore drill, and persistent runner/recovery remain incomplete. These involve security, CI, or production boundaries and require separate Owner approval. |
| 9 — Continuous evolution and QA | **IN PROGRESS.** Regression matrix, evidence verification, held-out acceptance, and release-gate code exist. | Roadmap status and execution metadata consistency is guarded by the read-only validator added in PR #308 and integrated into CI. Final completion still depends on Phases 7–8 and Owner evidence. |

## Latest capability expansion (PR #309)

Two deterministic capabilities from the `tesdw` capability lab were integrated into DW's existing runtime and Unified Brain: mechanical SI calculations and read-only historical market statistics. No model weights, second memory store, external runtime, or paid service was added. See [Capability Expansion Integration](CAPABILITY_EXPANSION_INTEGRATION.md).

## Open-source components embedded inside DW

- **Aider repository-map technique:** dependency-aware ranking is implemented in DW's `dw_context_engine.py` on DW's existing AST graph. No Aider package, source runtime, or external service is called.
- **mini-SWE-agent context compaction:** the strategy is adapted into DW's `ConversationEngine`. The MIT notice is in `THIRD_PARTY_NOTICES.md`. DW uses its own inference adapter and mailbox; mini-SWE-agent, its environment, shell executor, and dependencies are not installed or called.
- **SWE-agent/OpenHands execution runtimes are not embedded wholesale.** DW already owns the planner, TaskLedger, executor, validator, recovery, and evidence journal. Importing a second shell/execution runtime would duplicate state and widen authority instead of closing a proven gap.

## Evidence and policy interpretation

- `roadmap_evidence.json` contains only Phase 0 because it is the Owner-acceptance ledger. It must not be populated with phases that the Owner has not accepted.
- `roadmap_execution.json` marks Phases 1–6 implementation-complete and acceptance-pending; the prose roadmap had stale in-progress labels. The new validator enforces agreement without changing acceptance.
- The Phase 7 diagnostics matrix remains excluded as previously directed by Owner. Phase 7 code is still exercised by full Python regression, Native Engineering, and Runtime integration tests; this does not replace the missing Terminal write-route gate.
- The post-merge Inferway run `52952140593` failed before non-streaming/streaming because the provider returned HTTP 429 despite one bounded retry. The response showed remaining quota, no paid fallback, and no self-coding patch. This is a provider rate-limit result, not evidence that DW generated incorrect code. The retry budget is being increased conservatively; a fresh live run must confirm it.
- No critical authentication/authorization, secret, credential, cryptography, CI privilege, production, deployment, destructive-operation, paid-infrastructure, or external-repository boundary is changed by this audit.
