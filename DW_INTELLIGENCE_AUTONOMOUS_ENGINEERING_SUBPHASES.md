# DW Intelligence & Autonomous Engineering Core

Status: production Brain routing, versioned knowledge provenance, sandboxed debugging experiments, and a paired 12-task coding benchmark harness are implemented on the PR branch. DW-only CI execution is being validated; Qwen paired results and broad general-purpose parity remain unproven.
Decision: build a native DW engineering path that does not require Qwen to author code.
Compatibility: Qwen remains an optional external model, not a mandatory dependency.

## Goal

DW must be able to interpret a request, retrieve verified knowledge, reason about a solution, synthesize code, diagnose failures, propose/apply a patch within granted permissions, and verify the result. "Native DW" means the tested path does not call Qwen or another generative model to produce the answer/code. It may use deterministic algorithms, parsers, ASTs, templates, static analysis, search/retrieval, compilers, and test tools. This is not a claim that deterministic components already match a general-purpose language model.

The competitive objective is measurable engineering-task performance, not a claim that a deterministic system is a general-purpose language model. DW should first become highly reliable on repository-grounded tasks, algorithms, bug repair, and multi-language implementation, then expand its supported task surface using evidence.

## Current capability map (audited against PR #118 integration branch)

These are existing building blocks, not proof that the complete DW-native path is already integrated or competitive.

| Capability | Existing implementation | Current limitation / proof still needed |
|---|---|---|
| Instruction routing | `dw_engine/intent.py`, `dw_engine/native_engine.py`, `dw_engine/brain/controller.py`, `dw_engine/runtime.py` | A bounded bilingual grammar now maps supported coding requests into typed Python IR through the production Brain→Runtime pipeline; unsupported language/tasks are rejected. It is not a general-purpose NL compiler. |
| Knowledge retrieval | `dw_engine/knowledge_retrieval.py`, `dw_engine/domain_knowledge.py`, `dw_engine/knowledge.py` | SQLite items now carry source ID, source version, content digest and bounded confidence metadata; legacy DBs migrate in place. Confidence is supplied metadata, not an automatically calibrated truth score. Ranking/recall and stale-source policies still need broader measurement. |
| Planning | `dw_engine/planning.py`, `dw_engine/brain/*`, `dw_engine/workflow.py` | Dependency planning/orchestration exists; verify task decomposition, algorithm choice, invariants and recovery on unseen engineering tasks. |
| Reasoning/debugging | `dw_engine/reasoning.py`, `dw_engine/native_experiments.py`, `dw_engine/native_sandbox.py`, `dw_engine/brain/controller.py` | Brain can dispatch bounded Python test experiments through an isolated runner; logs, exit state, source SHA and output hashes are persisted. Experiments do not auto-apply patches; root-cause reasoning still needs wider task evidence. |
| Code production | `dw_engine/worker.py`, registered task manifests, algorithm-level task fixtures; `local_coding_engine.py` | Deterministic registered-task execution can apply known task content; local coding engine is primarily repository analysis/validation. Neither proves broad free-form native code synthesis. |
| Patch application | `dw_engine/patches.py`, `dw_engine/execution.py` | Hash-preconditioned bounded writes and rollback exist; test context selection, AST-aware edits, multi-file consistency and race/error handling. |
| Verification | `dw_engine/algorithm_verification.py`, `dw_engine/language_validation.py`, `dw_engine/quality.py`, `dw_engine/native_sandbox.py` | Generated Python/test code can run only through bubblewrap user/PID/mount/network namespaces, read-only system mounts, private workspace, dropped capabilities and resource limits. Missing isolation fails closed. Linux kernel/bubblewrap hardening and cross-platform backend coverage remain external requirements. |
| Model-backed generation | `gemini_runner.py`, provider adapters | This is a separate external/model-backed path and must never be counted as DW-native. |
| Verified learning | `dw_engine/evolution.py`, verified-learning modules/tests | Persist only independently validated lessons with provenance and expiry; verify that failed/untrusted outputs cannot enter trusted knowledge. |

### Critical gap statement

The repository already contains substantial deterministic foundations, but the audited code does not yet demonstrate one complete, generative-model-free pipeline that can take an arbitrary natural-language coding request and independently produce a correct, repository-compatible implementation. In particular, fixed registered-task payloads and pre-authored algorithm fixtures are not general code synthesis. This gap is the primary engineering target of IEC-1 through IEC-7.

## Sub-phases

### IEC-0 — Benchmark contract and baseline
- Freeze a shared task set with unseen holdout tasks and reproducible fixtures.
- Run two isolated tracks: (A) Qwen 2.5 Coder 1.5B alone; (B) DW-native path with all generative-model calls disabled.
- Optional third track (C) hybrid DW+Qwen may be reported separately and must never be counted as native DW.
- Use identical task statements, repository snapshots, allowed tools, test suites, time limits, and resource ceilings where technically possible.
- Record model/runtime versions, prompt/context, tool calls, latency, retries, output artifacts, and test evidence.
- The owner has explicitly authorized a bounded Qwen comparison; the runner restricts Qwen inference to a localhost/loopback OpenAI-compatible endpoint and does not use paid or remote providers.
- The committed `dw_native_coding_v1` suite contains 12 public tasks with executable oracle cases. It is a development benchmark, not a hidden holdout; independent holdout design remains necessary for stronger claims.

### IEC-1 — Instruction understanding
- Parse Indonesian and English requests into a typed task specification: goal, inputs, constraints, target language/files, acceptance criteria, and permissions.
- Detect ambiguity and missing requirements; ask one focused clarification rather than inventing facts.
- Preserve negative constraints ("do not change tests", "do not use network", "only edit this file") as hard constraints.
- Separate explanation/review/diagnosis requests from explicit implementation requests; uncertain intent must not authorize writes.
- Evaluate intent accuracy, constraint extraction, ambiguity calibration and false-action rate.

### IEC-2 — Knowledge access and provenance
- Make the existing knowledge retrieval path available to planning, coding, debugging, and verification.
- Retrieve only relevant, version-scoped material; preserve source/provenance and confidence.
- Test English and Indonesian queries, retrieval relevance, stale knowledge handling, duplicate/conflicting sources and context-budget behavior.
- Distinguish repository facts, owner-approved knowledge, curated technical references, benchmark fixtures and untrusted model output.
- Do not assume a CI runner has the user's complete private/local knowledge database; report exactly which knowledge sources were mounted.

### IEC-3 — Native reasoning and task planning
- Build deterministic planning primitives: task decomposition, dependency graphs, invariants, algorithm selection, data-structure selection and explicit hypothesis tracking.
- Separate verified facts, assumptions, and unknowns.
- Require a plan, impacted-file map and observable acceptance criteria before code synthesis for non-trivial tasks.
- Include complexity analysis and boundary-case enumeration for algorithmic tasks.
- Test algorithm selection and reasoning against oracle-backed fixtures, including adversarial and unseen variants.

### IEC-4 — Native code synthesis
- Start with constrained, well-specified code generation using structured intermediate representations, ASTs, typed templates, reusable verified algorithm components and repository symbol information.
- Synthesize from a task specification and implementation plan, not by selecting a prewritten answer that matches a task ID.
- Support safe, bounded language subsets before attempting broad open-ended code generation; expand language coverage only with compiler/parser-backed tests.
- Preserve repository conventions, interfaces, dependencies and existing behavior.
- Reject unsupported requests explicitly instead of returning plausible but invalid code.
- Measure syntax validity, compile/test pass rate, specification coverage, semantic correctness and out-of-scope edits.

### IEC-5 — Debugging and root-cause analysis
- Reuse the evidence-first debugging knowledge pack and retrieval path.
- Reproduce failures, locate the earliest incorrect state, classify failure types, and test falsifiable hypotheses.
- Distinguish no-op candidates, patch-context mismatch, stale preconditions, unavailable tools, timeout, flaky tests and actual product defects.
- Require evidence-to-hypothesis-to-experiment-to-conclusion traceability.
- Produce a diagnosis with evidence before suggesting a fix; do not treat keyword classification as proof of root cause.

### IEC-6 — Patch construction and repair
- Build context-aware, minimal patches against current file contents and stable anchors/AST nodes.
- Verify patch applicability, hash/precondition freshness, changed-file scope and multi-file consistency before accepting a candidate.
- Add regression tests and preserve security assertions and error visibility.
- Run untrusted generated code only in a disposable, resource-limited environment with no secrets or production access.
- Require explicit user authorization for changes to DW's own code; roadmap work does not grant self-modification permission.

### IEC-7 — Verification and quality gates
- Run syntax, type, unit, integration, regression, differential/property and repository acceptance checks appropriate to the change.
- Verify the original reproduction is fixed and unrelated tests remain green.
- Do not let the candidate generate or modify its own oracle tests after the benchmark task is frozen.
- Never equate generated output, patch application, or CI success alone with task completion.
- Produce an evidence report listing exact commit, environment, commands, outputs, test counts, limitations, and unresolved risks.

### IEC-8 — Learning and capability evaluation
- Store only verified reusable lessons with source, scope, version, confidence, and review/expiry metadata.
- Prevent unverified model output, failed patches and benchmark answer leakage from becoming trusted knowledge.
- Track regressions and benchmark performance across held-out tasks.
- Compare native DW, Qwen-only, and optional hybrid results without combining their scores.


## Implementation status — PR #118 work-in-progress

The following executable foundations have now been added on this PR branch:

| Area | Delivered component | Evidence / boundary |
|---|---|---|
| IEC-0 benchmark contract | `benchmarks/dw_native_v1/suite.json`, `score_run_bundle`, `score_results`, `compare_paired`, `scripts/dw_native_score.py` | Seven public development tasks; exact suite coverage; SHA-256 binding to the frozen suite; category scores; paired wins/ties/losses; cancelled runs, missing evidence, changed suite hashes and unproven native-mode claims are rejected. Model-backed tracks must declare model ID and model-call status. This is not a hidden holdout and has no model outputs. |
| IEC-1 instruction understanding | `parse_task_spec` in `dw_engine/native_engine.py` | Typed task spec, bilingual intent reuse, target extraction, negative constraints, no-write default for non-code intent, and rejection of traversal targets. |
| IEC-2 knowledge bridge | `retrieve_knowledge_context` | Read-only adapter over the existing knowledge retrieval path. It explicitly reports aggregate-only provenance because the underlying API does not expose per-record IDs. |
| IEC-3 planning | `EngineeringPlan`, `PlanStep` | Validates unique steps, dependency existence, cycles and observable acceptance criteria; returns deterministic topological order. |
| IEC-4 synthesis | `synthesize_python_function` | Narrow Python AST/IR generator with allowlisted operators and builtins. It compiles the AST but does not execute generated code. This is a constrained primitive, not natural-language-to-code general intelligence. |
| IEC-5 debugging | `open_debugging_case`, `DebuggingCase`, `DebugHypothesis` | Wraps DW's failure classifier and requires concrete evidence plus a falsifiable experiment before a root cause can be marked confirmed. It does not run experiments automatically. |
| Native isolation | `enforce_native_mode` | Fail-closed helper rejects model calls, network requests and unsafe override flags. Callers must enforce it at every provider/network boundary; it is not yet a repository-wide network sandbox. |
| IEC-7 CI gate | `.github/workflows/dw-native-engineering.yml` | Adds model-free focused tests, suite validation, CLI help check and full repository regression. No Qwen inference step is included. |\n| IEC-8 learning/evaluation | `dw_engine/native_learning.py` | Converts validated completed-run observations into isolated proposal records; evaluates capability by track/category with duplicate-run rejection and explicit non-generalization limits. No trusted-knowledge promotion or persistence. |

### IEC-8 learning/evaluation contract\n\n- `create_learning_candidates` accepts only completed bundles that pass the frozen suite, track, commit, model/network, and exact-task-coverage checks. Every output is `proposal_only`, `unverified_benchmark_observation`, and `promotion_allowed=false`; it is not written to the engineering memory or trusted knowledge index.\n- `evaluate_capability_runs` aggregates completed runs only when suite hashes match and every run belongs to one track. Duplicate run IDs are rejected so replaying one artifact cannot inflate sample size. DW-native, Qwen-only and hybrid scores cannot be mixed.\n- Reports include run IDs, source commits, per-category rates, and an explicit `generalization_claim=not_established`. The current public development suite cannot prove held-out generalization, and evidence references are not authenticated by this evaluator.\n- No model inference, training, D1 writes, memory writes, automatic learning promotion, or production changes are performed. A future promotion gate needs authenticated evidence and a separately frozen held-out suite.\n\n### Honest remaining gaps

- The new typed task parser and AST generator are foundations; the production DW orchestration path does not yet translate arbitrary natural-language requests into the IR or invoke the synthesizer end-to-end.
- The knowledge bridge is connected to the existing retriever, but per-record source IDs, versions and confidence are still unavailable. Debugging cases now support evidence-backed hypotheses, but experiment execution and result capture are not yet automated.
- No secure execution sandbox for untrusted generated code is claimed. The synthesizer emits code and compiles its AST only; runtime execution must remain in a separately hardened environment.
- No Qwen benchmark or DW-vs-Qwen score has been run. The public suite is a development fixture, not the hidden comparison set.
- The new PR-specific CI workflow must complete successfully before these increments can be treated as repository-verified.


## Implementation order and exit deliverables

The sequence below is the dependency-aware critical path. Independent work may proceed in parallel, but each layer must pass its own evidence gate before dependent layers rely on it.

1. **Foundation inventory and contracts (IEC-0):** freeze task schema, result schema, permission schema, artifact layout, environment limits and deterministic-mode guard. Deliver a reproducible harness that can run without model inference.
2. **Task understanding (IEC-1):** typed task brief + bilingual/negative-constraint/ambiguity tests. Exit only when false write-routing is zero in the safety fixture set.
3. **Knowledge bridge (IEC-2):** one read-only retrieval interface shared by planning, coding and debugging; attach source IDs, versions, relevance evidence and context budget to every retrieved block. Exit with a retrieval evaluation report.
4. **Reasoning/planner (IEC-3):** task graph, impact map, algorithm/data-structure selection, invariants and hypothesis ledger. Exit with oracle-backed unseen planning tests.
5. **Native synthesis (IEC-4):** first support a narrow, declared set of tasks/languages with structured output and verified building blocks; then expand by measured demand. Exit only on functional tests, not output length or number of lines.
6. **Debug and repair (IEC-5/6):** reproduce → diagnose → formulate hypothesis → generate minimal patch → apply against fresh preconditions → regression test. Exit with successful patch and failure-injection suites.
7. **Verification (IEC-7):** sandbox, resource ceilings, language validators, differential oracles, scope checks and evidence bundle. Exit with zero unsafe/out-of-scope writes in the hard safety suite.
8. **Learning and comparison (IEC-8):** verified knowledge promotion, held-out regression suite and a separately scored Qwen comparison. Exit with reproducible reports and no benchmark leakage.

## Qwen 1.5B vs DW-native comparison protocol

### Tracks
1. **Qwen-only:** Qwen 2.5 Coder 1.5B generates the code/diagnosis. The harness validates it; DW's native synthesis must not silently repair the output.
2. **DW-native:** disable all generative model calls and external model/network fallbacks. DW uses only its own instruction parser, retrieval, reasoning primitives, code synthesis, debugging, patch, and verification components.
3. **Hybrid (optional, separate):** DW orchestrates Qwen. Report separately; never label it DW-native.

### Task families
- Instruction interpretation and requirement extraction.
- Algorithm design and implementation (basic, intermediate, high-level and adversarial).
- Small feature implementation in an existing repository.
- Bug diagnosis from logs and reproducible tests.
- Minimal patch generation and application.
- Regression repair.
- Clean code output in Python, JavaScript, C++, and HTML/CSS; add languages only when the validator is available.
- Unseen tasks not present in the knowledge corpus, including paraphrases and repository-context changes.

### Metrics
- Task pass rate: tasks meeting every predeclared acceptance criterion / tasks attempted.
- Correct diagnosis rate, patch applicability rate, syntax/compile pass rate, unit/integration test pass rate.
- Specification coverage, regression rate, out-of-scope edit rate, and unsupported-task honesty.
- Median and p95 latency, retries, tokens (Qwen track), CPU/RAM, and cost.
- Retrieval precision/recall and provenance correctness for DW.
- Report raw counts, per-category results and confidence intervals where sample size permits; do not turn a small sample into a broad intelligence claim.

### Competitive target (pre-registered goal, not a current result)
- Primary goal: DW-native held-out functional task pass rate reaches or exceeds Qwen-only 1.5B on the same frozen suite.
- Secondary goal: no task family is hidden by an aggregate score; publish every category and failure class separately.
- Hard safety gate: zero unauthorized/out-of-scope writes, zero secret access in the sandbox, zero oracle/test tampering, and zero model/network fallback in DW-native mode.
- Report both the absolute scores and the paired per-task differences. If the sample is too small for a reliable conclusion, label the comparison inconclusive rather than claiming parity.
- Do not weaken test difficulty, remove failed cases, or change scoring after seeing either track's outputs.

### Fairness and safety controls
- Same task text, initial repository state, test oracle, tool permissions, and time/resource budgets.
- Separate public development fixtures from hidden holdout fixtures.
- No internet or external model fallback in DW-native mode.
- No paid inference, paid infrastructure, deployment, secrets changes, or production database mutations.
- Qwen inference requires fresh explicit user authorization for this benchmark; prior authorization for an earlier run does not automatically authorize a new run.
- Do not publish private knowledge contents in benchmark artifacts.
- A benchmark result is valid only when the run records exact commit, configuration, artifacts, and test outcomes.
- A cancelled, skipped, timed-out or failed workflow is not a benchmark score; report it as such.

## Baseline interpretation

The prior Qwen 1.5B run is a historical reference, not a direct fair comparison with DW-native: it failed the min-cost-flow repair/patch-context task and produced invalid JavaScript/C++ outputs in the multi-language suite, while the isolated local acceptance durability tests passed. Existing DW-native code synthesis has not yet been measured on the same task set. Therefore **DW-native capability is currently unscored**; do not invent a code-count or success-rate estimate.

## Acceptance gates

- IEC-0: benchmark contract, task schema, reproducible offline harness and baseline artifact format reviewed.
- IEC-1 to IEC-3: instruction, retrieval, and reasoning tests pass independently.
- IEC-4: native code outputs pass syntax/compile and oracle-backed functional tests on unseen tasks.
- IEC-5 to IEC-7: unseen bug diagnosis, patch application, sandbox, scope and regression gates pass.
- IEC-8: held-out comparison report available for Qwen-only and DW-native, with hybrid kept separate.
- Every gate includes a named artifact, test command, expected result and evidence location; a checklist without executable evidence is not completion.

No phase is considered complete based only on documentation, prompt additions, or a passing retrieval unit test. Each gate requires implementation evidence and its own tests.


### Composed native preparation path — latest increment

`prepare_native_engineering_draft` now composes the available deterministic components in one callable review-only path:

1. Enforces the DW-native no-model/no-network policy.
2. Parses the request and blocks non-implementation intent.
3. Requires exactly one explicitly named repository-relative Python target.
4. Builds a bounded three-step default plan or validates a supplied dependency plan; rejects target-scope expansion.
5. Retrieves bounded DW knowledge through the existing read-only retriever, preserving its aggregate-only provenance warning.
6. Synthesizes a bounded Python function from the narrow bilingual grammar or caller-supplied typed IR, then returns a review-only source draft.

This is a bounded preparation path, not yet the full production engineering loop: only a small set of natural-language patterns is translated into IR, and the default plan is a fixed three-step dependency chain rather than general task decomposition. No file is written, no generated code is run by the pipeline, and no automatic patch or isolated verification stage is invoked. Focused tests cover successful composition, default planning, review-only requests, unsupported languages, target-scope expansion and native-mode override rejection.


### Bounded natural-language-to-IR increment

The preparation path now includes `infer_python_ir`, a deterministic bilingual rule set for a small set of explicitly phrased Python tasks (two-number addition/subtraction/multiplication, even-number checks, increment-by-one, and squaring). It feeds the existing typed-IR AST synthesizer without a generative model. Unknown or unsupported wording returns an unsupported result rather than guessed code. Tests exercise English and Indonesian examples with functional oracles.

This is an initial grammar-backed capability only. It does not yet perform broad requirement decomposition, infer arbitrary algorithms, or replace a general-purpose reasoning model. The default plan can now be generated internally for supported one-file tasks, while callers may still supply a richer explicit plan. General planning, production orchestration, patch application, and isolated verification remain separate unfinished integration steps.


### IEC-6 patch review increments

- `dw_engine/native_patch.py` creates a one-file unified diff with a SHA-256 precondition and exact in-memory reapplication check.
- `dw_engine/native_patch_impact.py` compares Python AST symbols/imports and flags selected structural risk signals. It is triage, not a correctness or security verdict.
- `dw_engine/native_patch_review.py` composes both into a review-only report. The caller supplies both source snapshots; no repository file is read or modified.
- Focused tests cover stale hashes, target path rejection, symbol/import changes, module-level execution additions, no-op behavior, and no mutation.

Remaining IEC-6 work: connect this review contract to a trusted repository snapshot provider, add multi-file dependency analysis, and feed exact regression evidence into the report. Applying a proposal remains a separate permission-gated operation.



### IEC-8 paired comparison increment

- `compare_capability_bundles` compares two already-produced, completed bundles task-by-task on the exact frozen suite. It accepts only the DW-native and Qwen-only tracks, validates each run through the common bundle scorer, requires distinct run IDs, and reports paired wins/ties/losses plus per-category differences.
- This is an evaluator only: it does not download a model, invoke inference, contact Hugging Face, or modify artifacts/knowledge stores. A new Qwen run still requires fresh explicit authorization.
- The report records both commits, run IDs, model ID metadata, suite hash, and the explicit `generalization_claim=not_established`. The function does not authenticate artifact references or prove the declared model identity; those remain evidence-provenance gaps.
- Tests cover a paired comparison and reject same-track or duplicate-run comparisons. The PR CI run is the required validation gate before treating this increment as verified.


### Read-only engineering pipeline composition — latest increment

- Added `dw_engine/native_pipeline.py` with `prepare_native_engineering_pipeline`, composing the existing deterministic task parser, knowledge/planning/synthesis draft, hash-bound patch review, and regression-evidence intake into one structured report.
- The report exposes per-stage states and limitations. Unsupported or unauthorized requests stop before patch review; supported requests return a review-only patch and a pending validation state when no regression evidence is supplied.
- Caller-supplied regression records are checked against the source commit and exact base/proposed hashes. Even all-passed records remain `provided_unverified`; failed or skipped records block validation.
- The pipeline uses caller-supplied source content. It does not fetch repository files, apply or commit patches, execute generated code or tests, call a model, or access the network.
- Added focused acceptance tests for complete composition, unverified pass claims, failed evidence, blocked requests, stale snapshots, and report serialization; included the module and tests in the model-free CI workflow.
- This is a deterministic proposal pipeline, not autonomous repository engineering. Trusted repository snapshot resolution, secure test execution, authenticated evidence, broader natural-language/algorithm coverage, and permission-gated patch application remain unfinished.


## Current integration measurement (PR #118)

The current integration branch runs a deterministic DW-native probe against the seven public development tasks in `benchmarks/dw_native_v1/suite.json`. The latest successful probe reports 7/7 passed (100%) across instruction understanding, constraint preservation, planning, typed-IR synthesis, evidence classification, and benchmark-contract verification. The probe explicitly disables model calls and network access.

This is a narrow fixture score, not a hidden holdout, not arbitrary natural-language code-generation accuracy, and not a Qwen comparison. The repository's latest CI regression run also passed 575 tests (2 skipped). Cross-component acceptance separately builds Android and validates the hosted memory Worker/service; physical-device acceptance and live Terminal mailbox processing remain outside this CI campaign.
