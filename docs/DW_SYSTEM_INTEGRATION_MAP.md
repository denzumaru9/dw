# DW System Integration Map

## Purpose
DW is one system with specialist modules, not a collection of independent scripts. Unified Brain is the control plane; Runtime is the composition root; specialist packages retain domain logic and expose narrow contracts.

## System flow
Owner authority -> Unified Brain -> Runtime observation and reconciliation -> objective/task planning -> capability orchestration -> specialist adapter -> evidence/validation -> task ledger and journal -> checkpoint/recovery.

Engineering flow:
instruction contract -> verified learning + knowledge retrieval -> plan validation -> bounded synthesis -> evidence-based debugging -> hash-bound patch proposal -> impact/review -> regression evidence intake -> evaluation gate.

Native engineering is callable through the Brain registry, but remains proposal-only: it does not write repository files, execute generated code, run tests, or invoke a model.

## Component ownership
| Domain | Owner | Components | Activation |
|---|---|---|---|
| Governance/control | Unified Brain | controller, registry, policy, objectives, state | Runtime |
| Composition | Runtime | runtime, workflow, CLI | Runtime |
| Conversation | Unified Brain + Conversation Engine | multi-turn session, mailbox history, bounded knowledge | Runtime; inference provider separately configured |
| Repository understanding | Repository intelligence | inventory, graph, search, context | Runtime |
| Coding | Local coding engine | source index, AST analysis, fixed validators, code extraction | Brain-bound; validators explicitly invoked |
| Intent/planning | Planning | goals, task planning, problem analysis, contracts | Runtime |
| Request understanding | Intent/clarification | intent classification and clarification contracts | Brain-bound |
| Native engineering | Engineering | native engine/pipeline/patch/review/validation/learning | Brain-bound, proposal-only |
| Provider inference | Provider adapters | loopback inference interface and provider status | Explicit local provider configuration |
| Execution | Executor | confined patches, worker, external worktree | Explicit task authorization |
| Validation | Assurance | validation, quality, review, language checks | Runtime |
| Reasoning | Reasoning engine | validation diagnosis and evidence-first repair protocol | Brain-bound |
| Algorithm assurance | Algorithm verification | differential and property verification for trusted callables | Brain-bound; not sandboxed |
| Architecture | Architecture analysis | static imports, cycles, layer boundaries | Brain-bound |
| Database review | SQL migration review | heuristic migration risk analysis | Brain-bound |
| Memory/knowledge | Continuity | journal, knowledge store, ledger, sync/outbox | Local Runtime; sync operator-invoked |
| Knowledge retrieval | Retrieval | curated and owner-approved technical context | Brain-bound |
| Recovery/evolution | Continuity | recovery, autonomy, evolution | Runtime and evidence gates |
| GitHub | Integration | PR plan, GitHub CLI, memory adapters | Explicit GitHub action |
| Terminal/Android | Transport | mailbox, runner, Android client/outbox | Manual workflow/device acceptance |
| Hosted memory | Infrastructure | Workers gateway, D1 schema, memory service | External service |
| Operations/identity | Operations | health, identity, release evidence | Local Runtime |
| Multimodal intake | Media processing | consent, MIME/size/digest checks, text-document extraction | Brain-bound; image/audio/video processors unavailable |

## Integration rules
1. Runtime is the single composition root for local deterministic services.
2. Unified Brain selects registered capabilities and enforces authority policy before invoking handlers.
3. Capability metadata alone never grants execution rights.
4. Native engineering, conversation, and provider status are exposed as distinct Brain capabilities; checking provider status never triggers inference. Conversation replies are routed through Brain policy and recorded with content hashes only; raw conversation history stays in the private mailbox.
5. Task lifecycle, memory, knowledge, recovery and checkpoints retain their data contracts while Runtime/Brain coordinates them.
6. GitHub writes, patch application, provider calls, memory sync, terminal execution, device work and production services remain explicit activation boundaries.
7. File presence or handler registration is not proof of end-to-end behavior.
8. Owner authority, zero-cost budget, secret boundaries, repository target restrictions and merge/deploy gates remain mandatory.

## Runtime audit
Runtime.integration_report() compares catalog coverage with actual Unified Brain handler health. It distinguishes brain_bound, separate_activation_boundary, and missing/unbound components. It is local and read-only; it does not contact Cloudflare, GitHub, model providers or Android devices.

## Honest limits
- Native synthesis is constrained, not arbitrary natural-language coding.
- Conversation continuity acceptance uses deterministic fixture inference; model-driven conversation quality, process reachability and provider model quality require separately authorized tests.
- External execution and patch application remain separate from proposal generation.
- GitHub, memory sync, terminal and hosted services are mapped but not automatically invoked.
- Android and hosted-service end-to-end acceptance remain separate campaigns.


## Repository-wide source ownership

The integration audit now enumerates tracked source files with `git ls-files` (and uses a filesystem fallback for non-Git fixtures). Every tracked source file must belong to a named component owner; unclassified files keep the audit in `integration_gaps`. Tests are classified as test support rather than production runtime. This makes future modules visible instead of silently treating the original catalog as exhaustive.

## Engineering continuity contract

The Brain's `native_engineering.prepare_engineering` operation now routes through Runtime. Runtime prepares the read-only pipeline, hashes the resulting report, appends a compact event to the append-only engineering journal, and registers a stable idempotent task in the private task ledger when a supported draft exists. The ledger remains `queued`: proposal preparation is not task completion, test execution, patch application, or acceptance. A later authorized execution/validation lifecycle must provide independently verified evidence before completion can be recorded.

Recovery remains fail-closed. Stale running leases are reconciled to failed/blocked states and journaled; they are never replayed automatically. IEC-8 learning candidates remain proposal-only and are not silently promoted into trusted knowledge.

## Acceptance campaign boundaries

| Campaign | Automated acceptance surface | What it does not prove |
|---|---|---|
| Brain / engineering | Native pipeline, Brain handler binding, source ownership audit, ledger and journal continuity, Python regression suite | General natural-language coding or arbitrary code execution |
| GitHub | PR planning/CLI contract tests and GitHub Actions evidence verifier | Permission to create PRs, merge, or deploy |
| Terminal | Authenticated mailbox, idempotent replies, runner contract and recovery tests | Live owner mailbox processing |
| Android | Android unit tests and debug build in its dedicated workflow | Physical-device/network acceptance |
| Hosted memory | Gateway typecheck/build/runtime tests, memory-service PostgreSQL tests, read-only Worker health/readiness check | Production data mutation, sync correctness under every failure mode, or deployment |

The Android and hosted-memory workflows are included in this PR's acceptance path filters. The terminal runner workflow is deliberately not dispatched: it processes owner messages using external credentials. No live mailbox messages are claimed or modified by this campaign.


## Verified learning and GitHub contracts

- `engineering_memory.get_verified_learning_context` is a Brain-bound read contract. It calls the journal's hash-chain verifier and exposes only successful repair outcomes whose validation and quality gates both passed, plus validated hosted repair envelopes.
- Runtime obtains this context through the Brain contract before preparing a native engineering proposal. The pipeline carries the bounded context into its review draft and records only its digest/count in the journal. It does not treat a proposed or failed repair as learning.
- `github_coordination.prepare_pull_request_plan` is a Brain-bound, read-only contract. It creates a validated PR plan; the GitHub CLI write adapter remains behind its separate explicit action boundary. The Brain does not create, merge, or deploy a PR through this contract.
- Native engineering proposal preparation registers a stable task-ledger item as `queued`. It is intentionally not advanced to `completed` until a separately authorized execution path and independently verified acceptance evidence exist.


## Full engineering lifecycle and measured capability

The native pipeline now emits explicit states for instruction understanding, knowledge/planning, code synthesis, debugging, patch review, regression evidence, and evaluation. Debugging evidence is classified without claiming a root cause until a falsifiable experiment is independently verified. The evaluation stage remains blocked/pending until authenticated execution and acceptance evidence are available.

The Brain binds native benchmark evaluation and proposal-only learning operations. Completed bundles must match the frozen suite, source commit, track, and evidence contracts. Learning candidates remain `proposal_only` with `promotion_allowed=false`; they are not promoted into trusted knowledge by benchmark scoring.

The CI capability probe runs the seven public development tasks deterministically with model calls and network access disabled. Its score is a narrow fixture-level capability measurement, not a hidden-holdout result, Qwen comparison, or proof of general-purpose code generation.


## Specialist engine synchronization with Unified Brain — 2026-12-25

The repository-wide catalog was split so a component cannot appear Brain-bound merely because a neighboring provider-status adapter is bound. In particular, provider_inference.get_inference_status is not evidence that the deterministic local coding engine is callable.

The current integration map now gives the following existing modules explicit Brain capability contracts:

| Existing engine/module | Brain capability | Bound operations |
|---|---|---|
| local_coding_engine.py + code_extraction.py | coding_engine | inspect_codebase, run_coding_validators, extract_code |
| reasoning.py | reasoning_engine | diagnose_validation_failure, structure_validation_feedback, engineering_reasoning_protocol |
| algorithm_verification.py | algorithm_verification | verify_algorithm |
| architecture_analysis.py | architecture_analysis | analyze_python_architecture |
| sql_migration_review.py | sql_migration_review | review_postgres_migration, review_migration_directory |
| knowledge_retrieval.py + domain_knowledge.py | knowledge_retrieval | retrieve_technical_knowledge, retrieve_domain_knowledge |
| intent.py + clarification.py | request_understanding | classify_task_intent, normalize_clarification_request |
| media.py | media_processing | validate_media_input, process_local_media_bytes |
| native_engine.py + native_pipeline.py + patch/impact/review/validation/sandbox/learning modules | native_engineering | prepare_engineering, run_debug_experiment, evaluate_capability_runs, propose_learning_candidates |

coding_engine.inspect_codebase is deterministic and read-only. run_coding_validators exposes only the repository-declared fixed validator commands; callers cannot supply arbitrary commands. The native engineering pipeline remains proposal-only and its patch review/regression-evidence stages are composed internally. The generic algorithm verifier accepts caller-supplied Python callables and explicitly reports that execution is not sandboxed or time-limited; it is a trusted in-process utility, not a safe arbitrary-code execution endpoint.

### Multimodal boundary

media_processing is now represented as its own Brain-bound component instead of being hidden under operations/identity. Its current processor verifies metadata, consent, size and digest, then extracts UTF-8 text from text/plain and text/markdown. PDF, image and audio processors are unavailable; video remains unsupported. This integration does not claim OCR, speech recognition, audio generation, image understanding or video understanding.

### Provider and model boundary

provider_inference remains distinct from coding_engine. Provider status is observable through Brain; model-backed conversation is invoked through the Brain's conversation.reply_to_message route. This catalog change does not enable external providers, remote inference, paid services, or a new model fallback.

The component inventory and Brain handler health must both report these exact operations as bound. This is still local integration evidence; it does not prove model quality, real-world multimodal perception, or unattended execution.
