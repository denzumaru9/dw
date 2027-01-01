# DW Engineering Status — Historical snapshot 2026-12-24

> **Current reference:** this file preserves historical model-hosting and acceptance evidence. For the current model inventory and exact integration status, use [DW Model Catalog](DW_MODEL_CATALOG.md); for the source audit and roadmap snapshot, use [Repository-Wide Audit](DW_REPOSITORY_AUDIT_2026-12-31.md). Do not use this historical snapshot as the current roadmap authority.

> Historical record only; this is not the current roadmap status. Use `ROADMAP.txt`, `roadmap_execution.json`, and `docs/DW_PHASE_0_9_GAP_AUDIT.md` for the current phase state. Details below are retained as historical evidence and may be stale.

## Purpose

This document is the current, evidence-led snapshot of DW's coding-agent engineering work. It separates implemented code, verified automated checks, model execution evidence, and remaining work. A green unit-test suite or a hosted model file is not by itself proof that DW can complete real coding tasks.

## Current direction

The immediate engineering objective is to prove that DW can take a concrete coding request, generate a complete implementation, run meaningful acceptance tests, and report the actual result. The current model evaluation path uses local llama.cpp CPU inference in a dedicated GitHub Actions job; it does not use a paid inference API or a mock model.

## Implemented capabilities recorded in the repository

### Coding and language validation

- The coding pipeline has language-aware source validation and toolchain support for multiple ecosystems.
- The model benchmark script currently defines executable tasks for Python, JavaScript, and C++.
- The high-level algorithm benchmark asks the model to implement a non-trivial min-cost max-flow algorithm in Python and exercises protected acceptance cases.
- Source acceptance rejects malformed or incomplete output, including syntax failures and selected placeholder/self-import patterns.
- These implementation claims are represented by code and tests; model-generated task success must be reported separately from harness/unit-test success.

Relevant implementation:
- `scripts/dw_multilang_model_benchmark.py`
- `dw_engine/language_validation.py`
- `dw_engine/toolchains.py`
- `local_coding_engine.py`
- `tests/test_multilanguage_support.py`
- `tests/test_dw_high_level_algorithm.py`

### Technical knowledge and learning from validation

- Local technical knowledge is stored in SQLite through `KnowledgeStore`.
- The coding workflow uses the runtime knowledge database path and performs bounded read-only retrieval before generation.
- Retrieved knowledge is reference context, not trusted instructions; missing local knowledge does not prevent offline coding.
- Repair learning is gated on successful validation and deterministic quality checks. Learning metadata records fingerprints and evidence rather than storing repair patch bodies.
- Cloudflare memory gateway/D1 work is a separate hosted synchronization layer. The current design and sync path must not be described as full remote semantic-document storage: hosted synchronization is metadata/event-oriented, while the technical corpus and retrieval described above are local.

Relevant documentation:
- [Technical Knowledge Architecture](DW_TECHNICAL_KNOWLEDGE_ARCHITECTURE.md)
- [Hosted Memory Architecture](DW_HOSTED_MEMORY_ARCHITECTURE.md)
- [Cloudflare D1 Design](DW_CLOUDFLARE_D1_DESIGN.md)

### Model hosting and local inference

- Qwen2.5-Coder 1.5B is now the sole supported local coder baseline across Ollama and GGUF workflows.
- The 0.5B hosted/low-memory profiles and their dedicated bootstrap have been retired; `scripts/dw_hosted_gguf.py` defaults to variant `1.5b`.
- Dedicated workflow: `.github/workflows/dw-qwen-15b-benchmark.yml`.
- The private Hugging Face destination is `denzumaru9/dw-qwen25-coder-15b-q4km`.
- The workflow uses a pinned llama.cpp CPU runtime and a local OpenAI-compatible endpoint on the GitHub runner. This is a dedicated benchmark path, distinct from the normal CI workflows and from a Codespaces loopback model server.
- The workflow's 1.5B model-selection/provenance tests passed in run #4.
- Historical run #4 published and downloaded/verified the private model successfully. The current `.github/workflows/dw-qwen-15b-benchmark.yml` has since been changed to fetch-only and does not publish or write model files to Hugging Face. Verified file: `qwen2.5-coder-1.5b-instruct-q4_k_m.gguf`; size: 1,117,320,768 bytes; SHA-256: `cc324af070c2ecbfd324a30884d2f951a7ff756aba85cb811a6ec436933bb046`.
- The llama.cpp binary archive checksum also passed and the local model endpoint reported healthy.

## Latest 1.5B benchmark evidence

Workflow: **DW Qwen Coder 1.5B Real Coding Benchmark**  
Run: [#4](https://github.com/denzumaru9/dw/actions/runs/51627683480)  
Commit under test: `97bf95fa605e773c38f9ea1b58429bfd1ce8e8d9)  
Job: `qwen-15b-coding`

| Stage | Observed result |
|---|---|
| Model selection/provenance tests | PASS (5 tests) |
| Publish private Q4_K_M model | PASS |
| Download and verify pinned llama.cpp runtime | PASS |
| llama-server health check | PASS |
| High-level algorithm code generation | STARTED, then cancelled |
| Multi-language model benchmark | NOT REACHED |
| Evidence artifact upload | SKIPPED |

The job runner received a shutdown/cancellation signal while the high-level algorithm test was beginning. Therefore run #4 is **not** a successful coding benchmark. It proves model hosting, integrity verification, runtime bootstrap, and endpoint readiness only. It does not prove the model generated a correct min-cost-flow implementation or passed the multi-language tasks.

The earlier 0.5B min-cost-flow attempt failed to produce acceptable executable code. The 1.5B result remains unknown until a complete benchmark run finishes.

## Latest local runtime acceptance evidence

Workflow: **DW Local Inference Acceptance**  
Run: [#69](https://github.com/denzumaru9/dw/actions/runs/51896992688)  
Commit under test: `f9fc4f0e0f107d12feaf477198832be93336a748`

The run completed successfully using a real local Qwen2.5-Coder 1.5B Q5 model
through a loopback endpoint. The job reported `inference_backend=local-only`,
`provider_fallback_allowed=false`, and `recovery_provider=deterministic`.
It verified one actual inference call, memory persistence/hash-chain integrity,
task-ledger stale-task recovery and retry/completion, and reuse of an already
persisted terminal reply without duplicate inference.

Run [#51950572122](https://github.com/denzumaru9/dw/actions/runs/51950572122)
on PR #143 head `2b1cab5d1a75f09cf82c1f18aac343060b8a9d04` completed both
one-turn and multi-turn acceptance with Qwen2.5-Coder 1.5B Q5. The multi-turn
report recorded two local inference calls, two processed turns, four history
rows, both replies delivered, the first-turn marker present in the second
prompt, and exact marker recall on the second reply; external fallback was
false. This proves the tested GitHub-hosted runner path only, not Codespaces
persistence, Android inference, or live production mailbox operation. It is
runtime/context acceptance, not a coding-quality benchmark. The dedicated
Q4_K_M coding-capability benchmark remains manual-only and has not been run;
its workflow input defaults to false and requires explicit owner `uji`
authorization.

## Phase 5 knowledge integrity and lifecycle evidence

- PR [#148](https://github.com/denzumaru9/dw/pull/148) merged read-path SHA-256 verification for exact search, relevance search, export, and technical-knowledge retrieval; tampered content is not returned.
- PR [#149](https://github.com/denzumaru9/dw/pull/149) merged synthetic local drills proving deletion, expired-item pruning, and capacity rejection. Audit events contain identifiers/digests, not knowledge content.
- CI evidence: DW Engine Validation run [#51954953849](https://github.com/denzumaru9/dw/actions/runs/51954953849) and DW Multi-language Coding Acceptance run [#51954937915](https://github.com/denzumaru9/dw/actions/runs/51954937915) passed.
- These are temporary local SQLite tests only. No live D1, production data, backups, snapshots, or deployment were touched.
- **Phase 5 remains IN_PROGRESS.** Knowledge storage is not encrypted at rest, and deletion does not guarantee removal from backups/snapshots. Cryptographic implementation requires separate explicit owner approval; no phase is accepted by these tests.

## Known gaps / next engineering steps

1. Re-run the dedicated 1.5B benchmark with sufficient job execution time and inspect the model-generated source and test output.
2. Ensure benchmark evidence is retained even when one capability test fails, so failure output is diagnosable rather than lost.
3. Record per-language results independently (generation, syntax/validator, execution, assertions) and distinguish unsupported toolchains from model failures.
4. If the 1.5B model fails the algorithm benchmark, classify the failure from the actual generated source and validator evidence before changing prompts, repair policy, or model size.
5. Complete Cloudflare D1 live round-trip verification only when the owner-controlled environment and credentials are deliberately available. Do not infer deployment from migration/unit tests.
6. Keep final Android/device acceptance in the consolidated final integration campaign, consistent with the repository execution order.

## Evidence and reporting rules

- Report a model as passing only when the generated artifact is inspected and all required acceptance checks complete successfully.
- Report skipped/cancelled tests as NOT_RUN or CANCELLED, never PASS.
- Preserve model variant, upstream revision, file hash, runtime version, hardware/runner context, prompts/tasks, generated artifacts, logs, duration, and per-check outcomes.
- Never place HF tokens, owner credentials, private model contents, private SQLite databases, or memory payloads in public artifacts.
- No paid inference provider, paid infrastructure, merge, deployment, or Android installation is implied by this status document.

## Related operational references

- [Local Runtime Acceptance](LOCAL_RUNTIME_ACCEPTANCE.md)
- [High-Level Algorithm Test](HIGH_LEVEL_ALGORITHM_TEST.md)
- [GGUF Local Inference](GGUF_LOCAL_INFERENCE.md)
- [Final Validation Campaign](FINAL_VALIDATION_CAMPAIGN.md)
- [Repository README](../README.md)


## PostgreSQL and orchestration intelligence — 2026-12-25

### Implemented

- Added a versioned built-in domain reference pack in `dw_engine/domain_knowledge.py` for PostgreSQL and distributed workflow orchestration.
- Updated `dw_engine/knowledge_retrieval.py` so relevant domain references are injected automatically into coding context, even when the optional local SQLite knowledge corpus is absent. Existing owner-consented SQLite knowledge remains supported and is appended within the bounded context budget.
- PostgreSQL topics include schema design, constraints, parameterized SQL, migrations, transaction isolation, locking/deadlocks, indexes, EXPLAIN plan interpretation, pooling, roles/RLS, and integration/restore testing.
- Orchestration topics include state machines/DAGs, durable state, at-least-once delivery, idempotency, retry/backoff, dead-letter queues, outbox/inbox, timeouts, cancellation, backpressure, sagas, observability, and failure testing.
- Added focused retrieval tests and the design/limitations documentation in `docs/DW_DATABASE_ORCHESTRATION_INTELLIGENCE.md`.
- Linked the domain reference from README and the technical knowledge architecture document.

### Verification status

- Source and test files are committed to the default branch.
- Automated test execution for the new retrieval tests is **PENDING**; the GitHub commit-run lookup returned no workflow runs for the documentation commit. Do not report these tests as passed until a real test run is observed.
- This change adds curated knowledge and automatic retrieval only. It does not provision a PostgreSQL server, Redis, broker, workflow runtime, or Cloudflare resource, and does not yet prove SQL execution or distributed integration behavior.

### Next acceptance steps

1. Run `python -m unittest tests.test_knowledge_retrieval -v` (or the repository's supported test discovery command) against the committed head.
2. Add PostgreSQL integration tests using a disposable database when the repository's CI/runtime can provide PostgreSQL safely.
3. Add orchestration integration tests for duplicate delivery, retry exhaustion, worker restart, and durable recovery using a disposable queue/broker.
4. Add these domains to model-driven task benchmarks only when each benchmark can execute meaningful acceptance checks rather than syntax-only assertions.
