# DW — Standalone Engineering Engine



## Current target: Python-first engine, Android Phase 13 (2026-12-31)

DW is developed and integrated through its existing Python runtime first. Android is a separate Kotlin runtime implementation scheduled for Phase 13, after the Python engine path and shared contracts are stable. Phase 7 is Python engine integration only; Android is not part of Phase 7. GitHub remains source/CI/release distribution, while Cloudflare and Phase 10 are optional adapters.

Execution priority:
1. Complete Phase 1 manual acceptance while developing its four cognitive sub-phases in order: 1.A semantic request understanding, 1.B conversation state/context, 1.C hybrid semantic memory retrieval, and 1.D multi-step reasoning/answer verification. These sub-phases are an engineering backlog under Phase 1, not new official phases and do not change roadmap execution metadata.
2. Complete Phase 2 Unified Brain/objective lifecycle with one ObjectiveEngine owner.
3. Integrate the existing repository, task, memory/knowledge, and multimodal engines in Phases 3–6.
4. Prove the single Python composition/runtime path in Phase 7.
5. Complete reliability/security assurance and continuous QA in Phases 8–9.
6. Complete planned research and contract freeze in Phases 11–12, then execute Android integration in Phase 13 when separately authorized.

The detailed scope, module owners, integration rules, and acceptance criteria for sub-phases 1.A–1.D are maintained in [DW Engine-Aligned Roadmap Map](docs/DW_ENGINE_ROADMAP_MAP.md) and [DW System Integration Map](docs/DW_SYSTEM_INTEGRATION_MAP.md). Their implementation status is tracked separately from Phase 1 acceptance.

See [Phone-First Architecture](docs/PHONE_FIRST_ARCHITECTURE.md), [Python-to-Kotlin Module Map](docs/PYTHON_ANDROID_MODULE_MAP.md), [Engine-Aligned Roadmap Map](docs/DW_ENGINE_ROADMAP_MAP.md), and the [Context Recovery Protocol](docs/CONTEXT_RECOVERY_PROTOCOL.md) for evidence-based recovery after interrupted sessions or context loss. The Android tree already contains Kotlin Core source; source presence is not proof of complete runtime composition, local inference, or Vivo Y16 acceptance. Phase 0 is owner-accepted COMPLETE (19/19 manual checks, 2026-12-30). Phase 1 implementation is merged but manual acceptance remains pending. Phase 2 implementation is merged (PR #277); formal phase acceptance remains separate. PR #309 is also merged and adds the mechanical-engineering and historical-market-analysis capabilities. Phase 10 remains a separate optional bridge workstream.


### Runner status caution
Terminal Runner remains active and event-driven through authenticated `repository_dispatch` (type `dw-terminal-mailbox-message`); the workflow `.github/workflows/dw-terminal-runner.yml` does not declare `workflow_dispatch` or a schedule. The authenticated Cloudflare TerminalHub dispatches after a mailbox insert. Each runner invocation claims one message and uses a local Qwen2.5-Coder 1.5B Q5_0 model on its ephemeral GitHub Actions host. This is workflow configuration, not a guarantee of always-on inference or successful processing for every message. There is no schedule or unattended polling, and there is no scheduled backlog recovery path; dispatch failures or bursts may leave messages pending until a later trigger.

### Roadmap state caution
`roadmap_execution.json` schema 2 is the current execution authority: roadmap status `active`, `dispatch_mode=implementation_queue`, `active_phase=7`, `implementation_completed_phases=[1,2,3,4,5,6]`, and the owner-authorized implementation queue contains Phases 1–9. Phase 7 is Python engine integration; Android has been moved to planned Phase 13. Phase 0 is `COMPLETE` and `accepted_phases=[0]`; Phase 1 implementation is merged but manual acceptance is pending; Phase 2 implementation is merged (PR #277), but formal phase acceptance remains pending. Phases 11–13 are planned and not dispatchable in the current queue. This queue does not accept phases or bypass dependencies, and grants no critical security/authentication/authorization/privilege changes. Phase 0 acceptance is recorded in `roadmap_evidence.json` and `docs/PHASE_0_MANUAL_ACCEPTANCE_2026-12-30.md`. Phase acceptance remains a separate evidence-backed gate. See [Project Rules](PROJECT_RULES.md), [Roadmap](ROADMAP.txt), and [Operations Runbook](docs/OPERATIONS_RUNBOOK.md).

DW (Deterministic Worker) is an independent, repository-agnostic engineering engine. Its deterministic foundation is implemented in the `dw_engine/` package and is designed to keep discovery, planning, execution, validation, review, memory, recovery, GitHub coordination, and autonomous state transitions behind explicit contracts.

## Independence and safety contract

- This repository is the sole source of truth for DW's engine, roadmap, runtime configuration, tests, and workflows.
- No external application repository is fetched, cloned, or read unless a future target is explicitly configured and separately authorized.
- Python DW inference defaults to an explicit local-loopback adapter; Inferway is also available only when explicitly selected. There is no automatic provider rotation or fallback. Android source already contains `LocalInferenceProvider.kt`, `LlamaCppInferenceProvider.kt`, and `LocalModelManager.kt`; actual composition, native build, GGUF generation, and physical-device acceptance remain separate Phase 13 validation gates.
- Patch execution requires explicit task path authorization, existing regular files, SHA-256 preconditions, bounded patch size, and rollback on a failed write sequence.
- Validation uses argument arrays with `shell=False`, confined working directories, and timeouts.
- Validation/evidence coverage is fail-closed: every changed path must be represented before acceptance. Independent review is optional, not a required phase gate.
- The deterministic quality gate checks credential patterns, conflict markers, Python syntax, subprocess shell use, and regression-test presence.
- Merge and deployment are separate gated transitions requiring explicit authorization; core GitHub integration only prepares auditable PR plans.

## Local GGUF inference in Codespaces

When Codespaces cannot resolve Ollama Registry or Hugging Face, use the manual official model relay and pinned llama.cpp bootstrap in [GGUF local inference bootstrap](docs/GGUF_LOCAL_INFERENCE.md). Inference remains on the Codespaces host. Terminal Runner is event-driven through authenticated mailbox events using `repository_dispatch`; its workflow has no manual `workflow_dispatch` or scheduled polling trigger.

## Terminal local inference workflow and research acceptance

The event-driven Terminal Runner workflow is configured for local Qwen2.5-Coder 1.5B Q5_0 inference on an ephemeral GitHub Actions runner; Inferway is not required and external fallback is disabled. This is an event-triggered job, not an always-on inference endpoint. DW Research Agent filters off-topic sources and adds a source-ID constrained automatic claim evidence assessment. The live internet research test is a separate manual workflow and must be run after deployment. See [Research Runtime and Acceptance](docs/RESEARCH_RUNTIME_ACCEPTANCE.md) for the exact runtime, evidence boundaries, and test sequence.

## Quick start

Requires Python 3.11+.

```bash
python -m unittest discover -s tests -v
python -m dw_engine discover --root .
python -m dw_engine verify-memory --db .dw/memory.sqlite
python local_coding_engine.py --validate --output dw-validation.json
```

The discovery command is read-only and only reports detected project manifests and suggested checks; it never executes those checks. Validation commands are supplied explicitly by the operator or a trusted workflow.

## Encrypted Local Knowledge

Owner-consented knowledge content is encrypted at rest with AES-256-GCM. Runtime setup, migration behavior, key-loss cautions, and metadata visibility are documented in [DW Local Knowledge Encryption](docs/KNOWLEDGE_ENCRYPTION.md). A key must be configured as `DW_KNOWLEDGE_ENCRYPTION_KEY`; there is no plaintext fallback.

## Owner-Controlled Memory Sync

Hosted memory synchronization is opt-in and is not started in the background. The read-only status command does not create or migrate a database. The dry-run command does not create a network client or make a network request.

```bash
python -m dw_engine memory-sync status --db .dw/memory.sqlite
python -m dw_engine memory-sync run --dry-run --db .dw/memory.sqlite
```

An actual sync requires an owner-enrolled installation and these runtime environment variables:

- `DW_MEMORY_GATEWAY_URL`: the owner-configured HTTPS gateway origin.
- `DW_MEMORY_INSTALLATION_ID`: the registered installation identifier.
- `DW_MEMORY_INSTALLATION_TOKEN`: its revocable installation credential.

After securely configuring those values, invoke the network operation explicitly:

```bash
python -m dw_engine memory-sync run --db .dw/memory.sqlite
```

### Owner-confirmed tombstone reconciliation

If sync reports `tombstone_reconciliation_required`, inspect the exact server cutoff in the response. Reconciliation is a separate owner action and requires the exact cutoff value to be supplied; it first re-reads the authenticated server sync state and refuses a mismatch:

```bash
python -m dw_engine memory-sync reconcile-tombstone --confirm-cutoff 123 --db .dw/memory.sqlite
```

Replace `123` with the exact non-zero `tombstone_through_server_sequence` reported by the server. The command logically invalidates matching downloaded and uploaded sync records from active local downloaded-event queries and advances the local download cursor to the cutoff. It records a metadata-only append-only audit event. It does **not** physically erase the historical journal or event payloads. A newer server cutoff blocks sync again and requires a new exact owner confirmation. A server cutoff regression below the locally confirmed value fails closed.

Credentials are never stored in SQLite, printed by status output, or written to logs. A missing/revoked credential, incompatible schema, integrity failure, or unresolved quarantine blocks the affected sync operation while local SQLite remains available. No hosted service or cloud resource is provisioned by these commands.

## Human Clarification

DW can return a structured `NEEDS_INPUT` result instead of guessing when a task lacks a blocking requirement, decision, or authorization. The pending question is saved to `.dw/clarification-request.json`; the high-level capability assessment reports it as skipped/needs-owner-input rather than a false pass or an ordinary implementation failure.

Inspect and answer a pending question:

```bash
python -m dw_engine.clarification_cli show
python -m dw_engine.clarification_cli answer --text "The required decision or missing detail."
```

The answer is bound to the exact request ID. On the next DW generation run, a matching answer is injected as owner-provided task context and the consumed request/answer files are cleared. In GitHub Actions, a pending request is uploaded as the `dw-clarification-request` artifact. Clarification does not grant new permissions; authorization-sensitive work remains blocked until separately authorized.

## Evidence-Led Recovery

DW classifies validator evidence into concrete failure families (output contract, patch/source mismatch, scope, locality, source contracts, tests, runtime, timeout, environment, and authorization). The engineering protocol then directs repair at the failed invariant rather than repeating prompts or changing unrelated code. Mechanical metadata issues are normalized deterministically, and generation uses five distinct recovery strategies with exact-source re-anchoring. If the task remains blocked after those strategies, DW asks a task-specific question requesting the missing expected behavior and a verifiable example; it does not treat exhausted retries alone as proof that owner input is needed.

## Current engineering status

See [DW Model Catalog](docs/DW_MODEL_CATALOG.md) for exact model/provider profiles and their integration/acceptance status, and [Repository-Wide Audit](docs/DW_REPOSITORY_AUDIT_2026-12-31.md) for the current source audit. [DW Engineering Status](docs/DW_ENGINEERING_STATUS.md) is retained as a historical evidence snapshot.

## Database and Orchestration Intelligence

PostgreSQL engineering, system architecture, and distributed workflow orchestration are first-class knowledge domains. Their curated references are automatically retrieved for relevant coding tasks, including MVCC/vacuum, query planning, index design, migration safety, SLOs, service boundaries, consistency models, resilience, queue semantics, idempotency, retries, outbox/inbox, and recovery. See [Database Engineering and Orchestration Intelligence](docs/DW_DATABASE_ORCHESTRATION_INTELLIGENCE.md) and [Technical Knowledge Architecture](docs/DW_TECHNICAL_KNOWLEDGE_ARCHITECTURE.md). The [Algorithm and Coding Mastery Curriculum](docs/DW_ALGORITHM_MASTERY_CURRICULUM.md) now defines Level 7 — Grandmaster Engineering and its evidence gate. DW also includes an executable static Python architecture analyzer (import graph, cycle detection, fan-in/fan-out, optional layer-boundary checks) integrated into offline engineering reports. The same report includes an advisory PostgreSQL migration risk scanner for destructive DDL, unbounded writes, index-lock risk, and risky column changes; see [Grandmaster Engineering Runtime](docs/DW_GRANDMASTER_ENGINEERING_RUNTIME.md). These references are not substitutes for real model-driven tasks, disposable PostgreSQL integration tests, or architecture/failure acceptance.

## Coding and Algorithm Capability Assessment

The restored six-tier **model-driven** algorithm assessment is `tests/test_dw_algorithm_levels.py`, documented in [Six-Tier Algorithm Capability Assessment](docs/SIX_LEVEL_ALGORITHM_ASSESSMENT.md). It evaluates Very Low, Low, Mid, Upper, High, and Very High using a local-only model in six isolated repositories, protected acceptance tests, a 120-second per-level generation limit, and one bounded repair attempt. It is opt-in; PR CI verifies the harness remains safely skipped without downloading model weights. A skipped assessment is NOT_RUN, never PASS.

## Identity

DW has a canonical, versioned identity and operating charter distinct from ENCEP. The Runtime loads and journals this contract, and the local coding prompt receives it as trusted operating context. Inspect it with `python -m dw_engine identity`. See [DW Identity & Operating Charter](docs/DW_IDENTITY.md).

## Architecture

- `dw_engine/runtime.py`: composition root and event journaling.
- `repository.py` and `toolchains.py`: bounded repository inventory and manifest-based ecosystem detection.
- `planning.py` and `execution.py`: deterministic dependency planning and task-scoped patch execution.
- `patches.py` and `paths.py`: preconditioned writes and filesystem confinement.
- `validation.py` and `review.py`: deterministic checks and fail-closed review coverage.
- `memory.py` and `recovery.py`: hash-chained SQLite evidence and bounded recovery decisions.
- `github.py` and `autonomy.py`: PR planning and explicit operational gates.

See [Standalone Architecture](docs/LOCAL_CODING_ARCHITECTURE.md), [DW Roadmap](ROADMAP.txt), [Android release procedure](docs/ANDROID_RELEASE.md), [Threat Model](docs/THREAT_MODEL.md), [Incident Response](docs/INCIDENT_RESPONSE.md), [Backup/Restore Strategy](docs/BACKUP_AND_RESTORE_STRATEGY.md), and [WORK_LOG.md](WORK_LOG.md). The roadmap defines phases 0–13; Phase 10 is the optional ChatGPT ↔ DW Direct Communication Bridge described in [Phase 10 Bridge Specification](docs/PHASE_10_CHATGPT_DW_BRIDGE.md). The owner-only ingress, signed TerminalHub relay, local Brain round-trip, same-session multi-turn context, and duplicate-ingress behavior passed live synthetic acceptance on 2026-12-27; no paid AI API/model/relay path was used. `roadmap_execution.json` remains the execution authority for the existing implementation queue; Phase 10 does not change accepted phase state or authorize protected auth/secret/deployment operations. Phase 7 is now the next Python engine integration phase; Android product/runtime integration is scheduled for Phase 13. No Android build or device acceptance is implied by Python CI. The current implementation queue remains Phases 1–9, with Phase 7 active and Phases 11–13 planned but not dispatchable. Phase acceptance remains separate from implementation completion. Phase 0 was owner-accepted on 2026-12-30 based on the 19/19 manual checklist recorded in `roadmap_evidence.json`. Phases 1–9 remain unaccepted until their own measurable evidence and owner acceptance are recorded.

## Model catalog and repository audit

The canonical [DW Model Catalog](docs/DW_MODEL_CATALOG.md) separates supported profiles from runtime-tested and task-quality-accepted models. It records Python local Qwen variants, explicit Inferway/Qwen4, multimodal Whisper/SmolVLM candidates, and the incomplete Android llama.cpp path. [Repository-Wide Audit](docs/DW_REPOSITORY_AUDIT_2026-12-31.md) records the source and documentation audit baseline.

## Qwen2.5 1.5B Instruct profile

DW includes an optional, separate `1.5b-instruct` GGUF profile for the official Qwen2.5 1.5B Instruct model. It is distinct from the existing coding-specialized `1.5b` profile and does not change the default model. See [Qwen2.5 1.5B Instruct integration and acceptance](docs/QWEN25_15B_INSTRUCT_INTEGRATION.md).

## Local model runtime and coding

Normal GitHub-hosted CI does not share the Codespaces loopback network and does not imply that a Codespaces model server is available. A separate, explicitly named workflow, `.github/workflows/dw-qwen-15b-benchmark.yml`, is an exception: it downloads the verified private GGUF to its own ephemeral runner, starts a pinned local llama.cpp CPU server, and attempts real coding benchmarks there. See [DW Engineering Status](docs/DW_ENGINEERING_STATUS.md) for the latest run evidence. Other actual generation workflows still require a reachable local model server in their own execution environment.

Configure the OpenAI-compatible local endpoint and two distinct locally installed models:

```bash
export DW_LOCAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions
export DW_LOCAL_MODEL=<installed-coder-model>
export DW_REVIEW_LOCAL_MODEL=<different-installed-reviewer-model>
python -m dw_engine.workflow preflight --root .
```

The preflight JSON includes a safe `inference` summary. It never prints the endpoint or sends a model request; `configured: true` confirms configuration only, not that the server or model is healthy. The independent reviewer must be a separately configured model; coder fallback is intentionally rejected.

To prove a real local request/response and exercise isolated SQLite memory, task-ledger, and mailbox recovery checks, use the [Local Runtime Acceptance procedure](docs/LOCAL_RUNTIME_ACCEPTANCE.md): `python scripts/dw_local_acceptance.py`. It sends one actual request to the configured loopback model, verifies the backend identity is `local`, and never uses a mock or external fallback. Run it in the same environment as the model server; a hosted GitHub runner cannot reach a Codespaces loopback endpoint.

For an owner-approved DW self-edit within the three pre-approved engineering files:

```bash
export DW_SELF_MODIFICATION_APPROVAL=OWNER_APPROVED
export DW_SELF_MODIFICATION_PATHS=dw_engine/execution.py,dw_engine/workflow.py,gemini_runner.py
python -m dw_engine.workflow generate --root . --task "Describe one bounded engineering change"
```

For an already-existing, clean external Git checkout, use `python -m dw_engine.workflow run --root /absolute/path/to/project --task "..."`. DW produces a reviewed patch artifact and does not apply, commit, push, merge, or deploy it.

When the local provider is selected but not configured or unavailable, generation stops; DW does not silently switch to Inferway or another provider and does not return a mock result. Inferway is available only through explicit provider selection. GitHub Actions validates repository changes; local generation runs beside the configured model server.


## External target runner

Run DW against an already-existing, clean external Git checkout:

```bash
python -m dw_engine.workflow run --root /absolute/path/to/project --task "Implement the requested feature"
```

The runner creates a detached, disposable Git worktree at the selected target's current HEAD. It runs the local generator, deterministic validation/quality checks, and the separately configured reviewer against the same diff. A successful run writes a patch and JSON evidence report under `~/.dw/targets/`; it does not apply the patch to the user's checkout, commit, push, open a PR, or deploy. A dirty target, DW's own repository, missing local model configuration, failed validation, or incomplete reviewer result is BLOCKED. No target is cloned and no GitHub/cloud credentials are passed to generator or reviewer subprocesses.

Memory defaults to a persistent local SQLite journal under the same private state directory. Set `--memory /absolute/private/path/memory.sqlite3` to select another local location. State directories use owner-only permissions where supported; database and sidecar files are restricted to the current user. The hash chain is verified before historical outcomes are used as model context.

High/critical-risk patches remain blocked by the worker. Coder and reviewer model identifiers must be separately configured and distinct. The hosted GitHub workflow validates DW but does not run generated patches against DW itself; hosted-runner memory remains ephemeral until a private external persistence service and its credentials are deliberately configured.

## Owner-controlled self-modification boundary

DW may inspect and diagnose its own repository. The Owner has authorized a narrow Phase 7 self-coding route: only an explicit coding command from an authenticated Owner Terminal session may reach `Runtime.execute_request()` through the existing `OwnerPolicy`, with results persisted via a PR. This route is not yet implemented. It does not authorize arbitrary free-text writes, bypassing path/task policy, automatic merge, deployment, or changes to auth, security, CI privileges, secrets, or production state.

## Repository visibility and memory policy

The repository intentionally remains **public during development**. Public visibility must not disable ordinary CI or PR creation. Operational workers and mailbox processing are controlled separately. Terminal Runner is event-driven: TerminalHub may dispatch the existing workflow through authenticated `repository_dispatch` when an owner mailbox event arrives. The workflow has no manual `workflow_dispatch` or schedule. This note records the policy without changing workflow behavior. Do not change repository visibility to private during development; changing it to private is a required operational-readiness step only when DW is judged ready to run.

Public visibility does not authorize publishing private data. SQLite databases, WAL/SHM files, memory snapshots, tokens, credentials, and user/private data must never be committed, uploaded as public artifacts, or placed in public branches. The standard GitHub Actions workflow uses runner-local ephemeral SQLite memory and does not require repository-private access.

The optional GitHub-branch SQLite snapshot adapter is deliberately separate from the normal workflow and remains fail-closed on public repositories. This restriction applies only to that durable snapshot transport, not to DW engineering or GitHub Actions generally. Until a private or encrypted non-public persistence backend is deliberately configured, memory continuity across hosted workflow runs is not guaranteed. See [Public Development & Memory Privacy Policy](docs/PUBLIC_DEVELOPMENT_MEMORY_POLICY.md).

## DW Terminal Android

The repository now contains a native Kotlin Android client under `android/` and a zero-cost, owner-authenticated message mailbox in `dw_engine/terminal.py`. The initial client supports sending messages, polling DW replies while the app is active, and storing the owner token encrypted with Android Keystore.

**Deployment distinction:** the local loopback mailbox documented below is a development mode. The current hosted Android path uses the dedicated Cloudflare Worker/D1/TerminalHub resources and the GitHub Actions mailbox runner; owner enrollment is documented in [DW Terminal Owner Login](docs/DW_TERMINAL_OWNER_LOGIN.md). The hosted resources are not provisioned by a normal repository build, and a successful APK build does not prove live login or message delivery.

Build the debug APK locally with Gradle 8.9 and Android SDK 35:

```bash
gradle -p android :app:assembleDebug
```

The GitHub Actions workflow `.github/workflows/dw-terminal-android.yml` builds the debug APK and retains it as a seven-day workflow artifact. It does not sign a release APK or publish an app to a store.

Start the local communication service:

```bash
python -m dw_engine.terminal token
export DW_TERMINAL_OWNER_TOKEN="<paste the generated token>"
python -m dw_engine.terminal serve --root . --db ~/.dw/terminal.sqlite3 --host 127.0.0.1 --port 8765
```

The token is generated once and must be kept private. Authenticated mailbox routes are throttled to 60 requests per client address per minute. Configure the Android app with the HTTPS origin of a trusted reverse proxy and the same owner token. The API refuses non-loopback binds and its SQLite mailbox requires a private database directory (0700 or stricter) plus a 0600 database file. Put a trusted HTTPS reverse proxy in front of the loopback listener; never expose its plain HTTP listener directly to the internet. The Android client rejects non-HTTPS URLs. No proxy, Worker, D1 database, domain, secret, or production service is provisioned by this repository change.

The first responder supports only `/help`, `/status`, `/memory verify`, and `/brain cycle`. Other text is acknowledged and stored but does not execute shell commands, generate patches, or modify repositories. Workflow dispatch, accepted generation, and blocked generation outcomes can create persisted DW-to-owner notifications in the same local mailbox; the Android app retrieves them while active. Background notifications, a signed release APK, and deployment of a public HTTPS endpoint are not yet implemented. These are separate readiness items, not implied by a successful APK build.
