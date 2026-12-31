# DW Unified Brain — Control-Plane Architecture

Status: canonical Brain architecture aligned to the engine roadmap (2026-12-31)  
Python composition root: `dw_engine/runtime.py`  
Roadmap: `ROADMAP.txt`  
Source map: `docs/DW_ENGINE_ROADMAP_MAP.md`

## Runtime ownership amendment

Python and Android are separate platform runtimes. Python is the active
implementation path through Phase 12; Android is scheduled for Phase 13.
Python composition belongs to `dw_engine/runtime.py`; Android composition
belongs to `DwCoreRuntime.kt`. Phase 7 is Python engine integration, not Android.

The existing `ObjectiveEngine` in `dw_engine/brain/objectives.py` is the
Python objective-state owner. Brain coordinates it; lifecycle persistence must
use that same injected instance and must not create a competing objective store.
The PR #277 revision follows this invariant; shared-engine identity, restart and
integration tests passed in the validation bundle. Formal phase acceptance
remains separate from implementation completion.

One owner per state domain, one composition root per platform, and one
request-to-evidence lifecycle are mandatory. Independent review is optional,
not a required phase gate. Validation and acceptance evidence remain required.

## Architectural distinction

DW Unified Brain is **not another reasoning model or Smart Intelligence Core**. It is the meta-control plane responsible for governing the mission, global operational state, capability selection, resource policy, execution lifecycle, evidence, and continuity of DW.

Reasoning, code generation, repository analysis, validation, review, recovery, and memory remain specialized capabilities. The Brain coordinates them through explicit contracts; it does not reimplement their intelligence internally.

## Logical layers

1. **Creator Authority & System Charter** — immutable operating boundaries, owner decisions, repository identity, and prohibited actions.
2. **Mission & Objective Control** — mission definitions, measurable outcomes, acceptance requirements, and lifecycle status.
3. **Global State Awareness** — repository state, active work, dependencies, capability availability, resource state, checkpoints, and blockers.
4. **Strategic Control** — prioritization, scheduling, dependency resolution, risk evaluation, and selection of the next permitted action.
5. **Capability Orchestration** — discovers and invokes specialist adapters such as reasoning, repository intelligence, coding, validation, review, recovery, and memory.
6. **Operational Governance** — authorization checks, isolation, budget limits, path boundaries, approval gates, and stop conditions.
7. **Evidence & Assurance** — independent validation, review provenance, acceptance decisions, and auditable evidence.
8. **Continuity & Evolution** — checkpointing, recovery after interruption, performance measurement, and evidence-based improvement proposals.

## Control loop

`Observe → Reconcile State → Select Objective → Decide → Authorize → Delegate → Verify → Accept/Block → Checkpoint → Continue`

The loop may continue automatically only when the next action is within existing authority and all required evidence is available. Missing authority or ambiguous requirements produce `NEEDS_OWNER`; failed evidence produces `BLOCKED`.

## Existing DW capabilities to orchestrate

- `Runtime`: current composition root and deterministic subsystem facade.
- `workflow`: current workflow coordination and specialist adapters.
- `runner`: isolated external-repository worktree and patch artifact lifecycle.
- `pipeline`: validation and quality gates; independent review is optional.
- `roadmap_dispatcher`: roadmap task selection.
- `dw_context_engine`: context and source understanding.
- `gemini_runner` / `llm_provider`: code-generation and inference adapters.
- `independent_reviewer`: separate review capability.
- `memory`: append-only engineering journal and verified retrieval.
- `autonomy` / `execution`: state transitions and execution boundaries.
- `recovery_agent` / `recovery`: bounded recovery decisions.

These are adapters/capabilities, not competing brains. The first integration milestone must avoid duplicating their internal behavior.

## Initial package boundary

`dw_engine/brain/` owns:
- Brain-level objective and decision contracts.
- A capability registry describing what each specialist can do.
- A controller that coordinates observation, planning, quality assessment, recovery, and state transitions through the existing Runtime.
- No direct model implementation, patch writer, GitHub writer, deployment client, or secret reader.

## Non-negotiable constraints

- DW worker execution must never target DW's own repository.
- This external owner-authorized engineering change is not permission for DW's worker to self-modify.
- No merge, deployment, paid resource, credential access, or production data mutation is included.
- High/critical-risk operations remain blocked in the worker.
- The repository remains public during development.
- Budget remains Rp0/USD0.
- Memory remains evidence storage/retrieval; do not claim model training or automatic weight updates.
- No capability/benchmark test is run unless separately authorized; routine CI and focused unit tests for this implementation are allowed.

## Delivery strategy

1. Establish Brain contracts, capability registry, and controller facade.
2. Connect mission/objective and global-state reconciliation to roadmap dispatch.
3. Add policy-aware scheduling and continuation.
4. Integrate specialist adapters behind one orchestration boundary.
5. Unify evidence, acceptance, checkpoint, and recovery.
6. Add operational monitoring and measured evolution proposals.
7. Prove a full isolated lifecycle before enabling unattended operation.

The authoritative phase sequence and ownership are now defined in `ROADMAP.txt` and `docs/DW_ENGINE_ROADMAP_MAP.md`. The former Phone-First Phase 7 placement is superseded; Android belongs to Phase 13.


## Integrated implementation status (2026-12-22)

Implemented in the current control-plane PR:
- Configurable fail-closed policy for zero budget, high/critical risk, worker self-modification, secret access, merge, deployment, and explicit external repository targets.
- Objective DAG validation, deterministic readiness, explicit activation, evidence-gated acceptance, and checkpoint serialization/restoration.
- Capability handler binding and policy-gated invocation; metadata registration alone cannot execute code.
- Verified journal reconciliation for task states and bounded, hash-chain-protected local checkpoints.
- UnifiedBrain status/error handling, decision journaling, objective selection, and lifecycle coordination.

Important limits:
- The policy is a local deterministic policy object, not cryptographic creator authentication or an identity provider.
- Reconciliation only knows task lifecycle events represented in the current journal; it is not live telemetry for every process, resource, or specialist.
- Checkpoints are local SQLite journal records; they do not provide cross-host or ephemeral-runner continuity by themselves.
- The adapter registry invokes only explicitly bound in-process handlers; it does not yet integrate every existing specialist module automatically.
- There is no unattended autonomous loop. The existing explicit-target generator consults Brain policy before starting; the Brain does not initiate generation itself. Merge/deployment remain disabled unless a separate operation-scoped owner approval is configured.
- Unattended operation must remain disabled until an isolated end-to-end lifecycle, interruption recovery, trusted evidence verification, and policy-bypass tests are proven. Independent review is optional, not a gate.


## Single-step control cycle

`UnifiedBrain.run_cycle()` performs one bounded tick: observe repository facts, reconcile the verified journal, choose the next eligible objective, and write a local checkpoint. It deliberately returns `execution_started: false`; it does not start a task, invoke a model, modify a repository, merge, or deploy. A trusted capability must be explicitly bound and invoked through the orchestrator as a separate policy-checked action.

This makes the decision/checkpoint portion executable and auditable without silently enabling unattended operation.


## Acceptance evidence contract

Objective acceptance now requires structured `EvidenceRecord` entries with a criterion identifier, source reference, SHA-256 digest, verifier label, and a passing result **plus an explicitly injected trusted evidence-verifier callback**. With no verifier configured, acceptance and restoration of accepted objectives fail closed. The verifier must independently retrieve/check the referenced artifact and validate its digest and trusted verifier provenance; the record's text fields and digest alone do not establish authenticity. The current repository does not yet ship a production CI-signature verifier, so accepted objectives remain unavailable by default until an owner-controlled trusted verifier is configured.


## Runtime integration

`Runtime.brain` lazily exposes the Unified Brain from the existing composition root. Workflow preflight now observes and reconciles through Brain, and the explicit-target generation entrypoint consults its external-target policy before starting. Trusted deterministic Runtime adapters are bound through the capability orchestrator for repository discovery, planning, quality, recovery, memory verification/evidence journaling, and lifecycle transitions. Model generation, patch writing, GitHub writes, merge, and deployment are not registered as Brain handlers.


## Mission/task linkage and capability health

Objectives may declare explicit task IDs. The Brain refuses to plan those tasks until the objective is active, verifies every linked task is supplied, then delegates ordering to Runtime's deterministic planner. The observation includes the configured zero-budget/authority summary and a capability health report. Capability health currently means every declared operation has a bound in-process handler; it does not probe remote services, external process liveness, or model-provider readiness.


## Fail-closed policy and full-journal recovery hardening

- The operation policy now uses an explicit allowlist. Unknown operations are denied instead of inheriting permission from the absence of a matching restriction.
- Journal verification streams rows instead of loading the entire event table into memory.
- The memory API exposes bounded sequence-cursor pages in both ascending and descending order. Learning context selects the newest matching evidence across the full journal.
- Global task reconciliation and checkpoint restoration walk every page after verifying the complete hash chain; the previous 1,000-event visibility limit is removed.
- These changes improve local journal correctness and bounded retrieval. They do not establish cross-host recovery, trusted verifier identity, or independent cryptographic evidence authenticity.

## DW Terminal communication boundary

The native Android client and local mailbox provide an owner-authenticated two-way message transport. The server accepts owner messages, the DW responder polls the local mailbox, and replies are made available to the Android client. The initial responder only exposes read-only status, memory verification, and bounded Brain observation/checkpoint commands. Free text is acknowledged without executing it.

The Android app requires HTTPS, stores the owner token encrypted with Android Keystore, and polls while active. The local WSGI service binds to loopback by default and must sit behind an owner-controlled HTTPS reverse proxy before a remote phone can connect. No remote service, domain, Cloudflare resource, production secret, or deployment is created by this implementation.

The communication transport is not a remote shell, a general-purpose AI chat model, a push-notification service, or proof of autonomous operation. Background notifications, complete operational deployment, and signed release packaging remain unimplemented. The debug APK is built as a CI artifact only.


## Startup recovery behavior

UnifiedBrain initialization now attempts to restore the newest valid local checkpoint after the runtime, registry, policy, and objective engine are initialized. It verifies the complete hash-chained journal and validates the checkpoint/objective snapshot before exposing restored state. Missing checkpoints leave a clean idle Brain; malformed or unverifiable checkpoints fail closed instead of silently resetting state. This covers process restarts that reuse the same local SQLite file only. It does not provide cross-host recovery or persistence for ephemeral hosted runners.


## Default capability binding coverage

The default registry now binds the deterministic control-plane surfaces that are safe to expose through UnifiedBrain: repository discovery, task ordering, quality assessment, recovery classification, memory append/verification, autonomy transition evaluation, global-state reconciliation, checkpoint create/restore, objective decision/activation/planning/acceptance, one bounded control cycle, and changed-path review coverage. The default registry health contract is expected to report every declared operation as bound.

Model generation, arbitrary command execution, patch application, GitHub writes, merge, deployment, and DW self-repository modification remain deliberately outside the default capability bindings. They require separate external-target, validation, review, and owner-approval gates; this registry expansion does not grant them.


Workflow dispatch, accepted external-target generation, and validation/review-blocked generation can write short DW-to-owner notifications into the same local mailbox. The Android client reads the persisted chronological history while active, so an owner can receive those updates on the next connection even if the app was temporarily offline. This is persisted polling, not Android push or guaranteed background delivery.


## Phase 2 lifecycle upgrade (2026-12-31)

The ObjectiveLifecycle facade is now integrated into UnifiedBrain as a separate, durable lifecycle API exposed through the existing objective-management capability registry. It complements the existing objective engine rather than replacing reasoning, task planning, or specialist handlers.

- Registration, activation, and acceptance are operation-ID idempotent. Reusing an ID with different canonical request content is rejected.
- Every successful lifecycle operation writes a journal event and an automatic bounded checkpoint containing the objective graph and lifecycle/evidence state. Recovery verifies the append-only memory journal and restores the latest checkpoint before rebuilding the operation ledger.
- Objective definitions are fingerprinted using canonical JSON and SHA-256. Re-registering an identical definition is safe; conflicting definitions for the same objective ID are rejected.
- Activation/acceptance pass through the injected policy authorization callback. Default authorization is limited to low/normal-risk lifecycle operations; high/critical risk is denied unless an explicit policy callback allows it.
- Acceptance still requires a trusted evidence verifier and criteria-complete evidence. A checkpoint cannot turn unverified evidence into accepted state.
- The public API exposes lifecycle status and deterministic ready/active/accepted lists. The facade records state and evidence but never launches execution.
- Recovery rejects malformed operation records, conflicting idempotency keys, invalid checkpoint schema, or unverified accepted evidence. It does not claim cross-host recovery or durability beyond the configured memory store.

Focused tests cover idempotency, deterministic dependency ordering, transition guards, authorization fail-closed behavior, evidence verification, checkpoint creation, restart recovery, and conflicting journal replay. The implementation remains IN_PROGRESS until the unified final validation and phase acceptance campaign are completed.

## Current scoped Terminal coding authorization — 2026-12-31

The Owner has authorized implementation of one explicit coding-request route from an authenticated Owner Terminal session to the existing `Runtime.execute_request()` through the existing `OwnerPolicy`, with results persisted through a pull request. The route is not yet implemented or accepted. This scope does not authorize arbitrary free-text writes, bypassing OwnerPolicy, automatic merge, deployment, or changes to authentication/authorization privileges. Until the route is implemented and validated, Terminal free text remains on the existing read-only/conversation path.
