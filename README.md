# DW — Standalone Engineering Engine


## Current execution order (2026-12-23)

**GitHub/Codespaces first; Android device acceptance last.** The current work order is:

1. Audit project rules, roadmap, repository/branch/PR state, workflow state, and dependencies.
2. Prove the DW runtime actually starts and handles real requests/tasks in GitHub/Codespaces. Green CI alone is not runtime evidence.
3. Prove roadmap reading, phase/objective selection, dependency handling, task lifecycle, and evidence reporting.
4. Evaluate real model inference and output quality in the available zero-cost GitHub/Codespaces environment. Record model/provider identity, environment, test prompts/tasks, actual outputs, reasoning/coding quality, consistency, errors, latency/resources, and limitations. Mock/canned responses are not model-quality evidence.
5. Verify Memory Service and engineering pipeline integration.
6. Complete roadmap phases in dependency order against individual acceptance gates. Independent lanes may run in parallel only within the currently authorized scope; integrate and verify each lane before phase acceptance. Keep one phase PR active at a time.
7. Perform Android/device tests only once in the consolidated final integration/acceptance campaign. No interim APK installation or GGUF import is requested during the GitHub-first stage.

`PROJECT_RULES.md` is the governance authority for permissions and safe operating boundaries; `ROADMAP.txt` defines phase scope/order/gates; `roadmap_execution.json` and `roadmap_evidence.json` remain the runtime authorization/evidence state. Documentation describing planned or historical phase status does not activate a phase. Current runtime metadata remains `reset_empty` / no active phase until explicitly and validly initialized.

### Runner status caution
The owner instructed that DW Terminal Runner remain disabled/not run for now. A read-only GitHub API check on 2026-12-23 returned workflow state `active`, while its YAML still contains a five-minute schedule. This means the workflow is registered/enabled; it does **not** prove a job is currently running. It conflicts with the owner's stated disabled state and must be reconciled without dispatching or enabling the workflow. Do not assume scheduled mailbox processing is available.

### Roadmap state caution
`ROADMAP.txt` defines Fase 0–9, but `roadmap_execution.json` currently says `reset_empty` with no active phase, and `WORK_LOG.md` contains an older reset-empty statement. Treat active/authorized phase as unresolved until these sources are reconciled. See [Project Rules](PROJECT_RULES.md), [Roadmap](ROADMAP.txt), and [Operations Runbook](docs/OPERATIONS_RUNBOOK.md).

DW (Deterministic Worker) is an independent, repository-agnostic engineering engine. Its deterministic foundation is implemented in the `dw_engine/` package and is designed to keep discovery, planning, execution, validation, review, memory, recovery, GitHub coordination, and autonomous state transitions behind explicit contracts.

## Independence and safety contract

- This repository is the sole source of truth for DW's engine, roadmap, runtime configuration, tests, and workflows.
- No external application repository is fetched, cloned, or read unless a future target is explicitly configured and separately authorized.
- External AI providers remain disabled by default. No automatic cloud fallback is permitted.
- Patch execution requires explicit task path authorization, existing regular files, SHA-256 preconditions, bounded patch size, and rollback on a failed write sequence.
- Validation uses argument arrays with `shell=False`, confined working directories, and timeouts.
- Review coverage is fail-closed: every changed path must be represented before approval is possible.
- The deterministic quality gate checks credential patterns, conflict markers, Python syntax, subprocess shell use, and regression-test presence.
- Merge and deployment are separate gated transitions requiring explicit authorization; core GitHub integration only prepares auditable PR plans.

## Quick start

Requires Python 3.11+.

```bash
python -m unittest discover -s tests -v
python -m dw_engine discover --root .
python -m dw_engine verify-memory --db .dw/memory.sqlite
python local_coding_engine.py --validate --output dw-validation.json
```

The discovery command is read-only and only reports detected project manifests and suggested checks; it never executes those checks. Validation commands are supplied explicitly by the operator or a trusted workflow.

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

## Low-Level Coding Assessment

The focused pull-request assessment runs `python tests/test_dw_basic_coding.py`, which exercises DW's registered-task Runtime path by creating a Decimal-based calculator and five protected unit cases. It does not require a local model download. The opt-in High-Level algorithm design assessment remains a separate, manually enabled test and is not invoked by this workflow.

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

See [Standalone Architecture](docs/LOCAL_CODING_ARCHITECTURE.md), [DW Roadmap](ROADMAP.txt), and [WORK_LOG.md](WORK_LOG.md). The roadmap intentionally remains empty pending owner acceptance of a new plan.

## External target runner

Run DW against an already-existing, clean external Git checkout:

```bash
python -m dw_engine.workflow run --root /absolute/path/to/project --task "Implement the requested feature"
```

The runner creates a detached, disposable Git worktree at the selected target's current HEAD. It runs the local generator, deterministic validation/quality checks, and the separately configured reviewer against the same diff. A successful run writes a patch and JSON evidence report under `~/.dw/targets/`; it does not apply the patch to the user's checkout, commit, push, open a PR, or deploy. A dirty target, DW's own repository, missing local model configuration, failed validation, or incomplete reviewer result is BLOCKED. No target is cloned and no GitHub/cloud credentials are passed to generator or reviewer subprocesses.

Memory defaults to a persistent local SQLite journal under the same private state directory. Set `--memory /absolute/private/path/memory.sqlite3` to select another local location. State directories use owner-only permissions where supported; database and sidecar files are restricted to the current user. The hash chain is verified before historical outcomes are used as model context.

High/critical-risk patches remain blocked by the worker. Coder and reviewer model identifiers must be separately configured and distinct. The hosted GitHub workflow validates DW but does not run generated patches against DW itself; hosted-runner memory remains ephemeral until a private external persistence service and its credentials are deliberately configured.

## Owner-controlled self-modification boundary

DW may inspect and diagnose its own repository, but its generation and execution paths reject writes to DW's own implementation, security policy, CI, tests, documentation, identity, and runtime-state paths. Only an external owner-authorized engineering process may maintain DW itself.

## Repository visibility and memory policy

The repository intentionally remains **public during development**. Public visibility must not disable normal engineering workflows, scheduled/manual worker runs, PR creation, or ordinary CI. Do not change repository visibility to private during development; changing it to private is a required operational-readiness step only when DW is judged ready to run.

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
