# DW — Standalone Engineering Engine

DW (Deterministic Worker) is an independent, repository-agnostic engineering engine. It can inspect a codebase, select bounded work, coordinate implementation providers, validate changes, request independent review, recover from failures, and preserve durable execution evidence.

## Independence contract

- This repository is the sole source of truth for DW's engine, roadmap, runtime configuration, tests, and workflows.
- DW does not fetch, clone, import, or read files, roadmap state, credentials, or workflow artifacts from any external application repository.
- DW has no runtime dependency on an external application checkout, monorepo layout, package manager, database, or deployment.
- All task state and engineering memory are stored within this repository or its own GitHub Actions artifacts.
- External model providers remain disabled by default. Local inference is restricted to an explicitly configured loopback endpoint. No automatic cloud fallback is allowed.

## Core capabilities

- Deterministic task dispatch and bounded patch application.
- Repository indexing and language/tool discovery.
- Optional local-model code generation with strict path and patch validation.
- Independent review and deterministic acceptance gates.
- Failure classification, blocked-task persistence, and recovery.
- Durable engineering memory and auditable Git/CI evidence.

## Quick start

Requires Python 3.11+ and Git.

```bash
python -m py_compile *.py
python -m unittest discover -s tests -v
python local_coding_engine.py --validate --output dw-validation.json
```

## Runtime configuration

See [Standalone Architecture](docs/LOCAL_CODING_ARCHITECTURE.md) and [DW Roadmap](ROADMAP.txt). All configuration keys use the `DW_*` namespace. Provider credentials are never required for deterministic analysis or tests.

## Repository structure

- Engine modules: repository context, dispatcher, execution, provider adapter, reviewer, recovery, memory.
- `tests/`: isolated unit and regression tests.
- `docs/`: architecture, security, operations, and acceptance contracts.
- `.github/workflows/`: DW-owned validation and execution workflows.
- `ROADMAP.txt`, `roadmap_execution.json`, `roadmap_evidence.json`: DW-owned roadmap and state.

## Scope boundary

DW is an engineering engine, not an application-specific roadmap. To operate on another repository in the future, that target must be explicitly configured and independently authorized. DW never assumes an external repository is its target.
