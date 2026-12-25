# DW Intelligence & Autonomous Engineering Core

Status: proposed roadmap; not yet implemented or benchmarked.
Decision: build a native DW engineering path that does not require Qwen to author code.
Compatibility: Qwen remains an optional external model, not a mandatory dependency.

## Goal

DW must be able to interpret a request, retrieve verified knowledge, reason about a solution, synthesize code, diagnose failures, propose/apply a patch within granted permissions, and verify the result. "Native DW" means the tested path does not call Qwen or another generative model to produce the answer/code. It may use deterministic algorithms, parsers, ASTs, templates, static analysis, search/retrieval, compilers, and test tools. This is not a claim that deterministic components already match a general-purpose language model.

## Sub-phases

### IEC-0 — Benchmark contract and baseline
- Freeze a shared task set with unseen holdout tasks and reproducible fixtures.
- Run two isolated tracks: (A) Qwen 2.5 Coder 1.5B alone; (B) DW-native path with all generative-model calls disabled.
- Optional third track (C) hybrid DW+Qwen may be reported separately and must never be counted as native DW.
- Use identical task statements, repository snapshots, allowed tools, test suites, time limits, and resource ceilings where technically possible.
- Record model/runtime versions, prompt/context, tool calls, latency, retries, output artifacts, and test evidence.
- Do not run model inference until the user explicitly authorizes that new bounded benchmark.

### IEC-1 — Instruction understanding
- Parse Indonesian and English requests into a typed task specification: goal, inputs, constraints, target language/files, acceptance criteria, and permissions.
- Detect ambiguity and missing requirements; ask one focused clarification rather than inventing facts.
- Evaluate intent accuracy, constraint extraction, and false-action rate.

### IEC-2 — Knowledge access and provenance
- Make the existing knowledge retrieval path available to planning, coding, debugging, and verification.
- Retrieve only relevant, version-scoped material; preserve source/provenance and confidence.
- Test English and Indonesian queries, retrieval relevance, stale knowledge handling, and context-budget behavior.
- Do not assume a CI runner has the user's complete private/local knowledge database; report exactly which knowledge sources were mounted.

### IEC-3 — Native reasoning and task planning
- Build deterministic planning primitives: task decomposition, dependency graphs, invariants, algorithm selection, and explicit hypothesis tracking.
- Separate verified facts, assumptions, and unknowns.
- Require a plan and acceptance criteria before code synthesis for non-trivial tasks.
- Test algorithm selection and reasoning against oracle-backed fixtures.

### IEC-4 — Native code synthesis
- Start with constrained, well-specified code generation using structured intermediate representations, ASTs, typed templates, and verified algorithm libraries.
- Support safe, bounded language subsets before attempting broad open-ended code generation.
- Preserve repository conventions, interfaces, and existing behavior.
- Reject unsupported requests explicitly instead of returning plausible but invalid code.
- Measure syntax validity, compile/test pass rate, specification coverage, and out-of-scope edits.

### IEC-5 — Debugging and root-cause analysis
- Reuse the evidence-first debugging knowledge pack and retrieval path.
- Reproduce failures, locate the earliest incorrect state, classify failure types, and test falsifiable hypotheses.
- Distinguish no-op candidates, patch-context mismatch, unavailable tools, timeout, and actual product defects.
- Produce a diagnosis with evidence before suggesting a fix.

### IEC-6 — Patch construction and repair
- Build context-aware, minimal patches against current file contents and stable anchors/AST nodes.
- Verify patch applicability and changed-file scope before accepting a candidate.
- Add regression tests and preserve security assertions and error visibility.
- Require explicit user authorization for changes to DW's own code; roadmap work does not grant self-modification permission.

### IEC-7 — Verification and quality gates
- Run syntax, type, unit, integration, regression, and repository acceptance checks appropriate to the change.
- Verify the original reproduction is fixed and unrelated tests remain green.
- Never equate generated output, patch application, or CI success alone with task completion.
- Produce an evidence report listing tests, outputs, limitations, and unresolved risks.

### IEC-8 — Learning and capability evaluation
- Store only verified reusable lessons with source, scope, version, and review/expiry metadata.
- Prevent unverified model output from becoming trusted knowledge.
- Track regressions and benchmark performance across held-out tasks.
- Compare native DW, Qwen-only, and optional hybrid results without combining their scores.

## Qwen 1.5B vs DW-native comparison protocol

### Tracks
1. **Qwen-only:** Qwen 2.5 Coder 1.5B generates the code/diagnosis. The harness validates it; DW's native synthesis must not silently repair the output.
2. **DW-native:** disable all generative model calls. DW uses only its own instruction parser, retrieval, reasoning primitives, code synthesis, debugging, patch, and verification components.
3. **Hybrid (optional, separate):** DW orchestrates Qwen. Report separately; never label it DW-native.

### Task families
- Instruction interpretation and requirement extraction.
- Algorithm design and implementation.
- Small feature implementation in an existing repository.
- Bug diagnosis from logs and reproducible tests.
- Minimal patch generation and application.
- Regression repair.
- Clean code output in Python, JavaScript, C++, and HTML/CSS.
- Unseen tasks not present in the knowledge corpus.

### Metrics
- Task pass rate: tasks meeting every predeclared acceptance criterion / tasks attempted.
- Correct diagnosis rate, patch applicability rate, syntax/compile pass rate, unit/integration test pass rate.
- Specification coverage, regression rate, out-of-scope edit rate, and unsupported-task honesty.
- Median and p95 latency, retries, tokens (Qwen track), CPU/RAM, and cost.
- Retrieval precision/relevance and provenance correctness for DW.
- Report raw counts and confidence intervals where sample size permits; do not turn a small sample into a broad intelligence claim.

### Fairness and safety controls
- Same task text, initial repository state, test oracle, tool permissions, and time/resource budgets.
- Separate public development fixtures from hidden holdout fixtures.
- No internet or external model fallback in DW-native mode.
- No paid inference, paid infrastructure, deployment, secrets changes, or production database mutations.
- Qwen inference requires fresh explicit user authorization for this benchmark; prior authorization for an earlier run does not automatically authorize a new run.
- Do not publish private knowledge contents in benchmark artifacts.
- A benchmark result is valid only when the run records exact commit, configuration, artifacts, and test outcomes.

## Baseline interpretation

The prior Qwen 1.5B run is a historical reference, not a direct fair comparison with DW-native: it failed the min-cost-flow repair/patch-context task and produced invalid JavaScript/C++ outputs in the multi-language suite, while the isolated local acceptance durability tests passed. Existing DW-native code synthesis has not yet been measured on the same task set. Therefore **DW-native capability is currently unscored**; do not invent a code-count or success-rate estimate.

## Acceptance gates

- IEC-0: benchmark contract and reproducible baseline harness reviewed.
- IEC-1 to IEC-3: instruction, retrieval, and reasoning tests pass independently.
- IEC-4: native code outputs pass syntax/compile and oracle-backed functional tests.
- IEC-5 to IEC-7: unseen bug diagnosis, patch application, and regression gates pass.
- IEC-8: held-out comparison report available for Qwen-only and DW-native, with hybrid kept separate.

No phase is considered complete based only on documentation, prompt additions, or a passing retrieval unit test. Each gate requires implementation evidence and its own tests.
