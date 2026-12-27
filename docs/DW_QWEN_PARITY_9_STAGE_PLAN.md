# DW Internal Engineering Parity — Nine-Stage Upgrade

**Target:** DW's own engineering capabilities, without Qwen calls in the DW-native track, reach measured engineering-task parity with the local Qwen 1.5B reference model.

**Reference configuration:** \`qwen2.5-coder:1.5b-instruct-q5_0\`, loopback-only, with external network access disabled. The exact model digest, runtime version, quantization, prompt, task-suite hash, hardware, and timeout must be recorded for every comparator run. If the reference artifact changes, it is a new baseline and must not be mixed with previous results.

## Measurement contract

A parity claim is permitted only when:
- DW-native and Qwen receive the same frozen task inputs and are scored against the same executable acceptance criteria.
- The DW-native track records \`model_calls=false\` and \`network_access=false\`; model-assisted DW output is reported separately and never counted as native.
- Every run records repository commit, suite SHA-256, model identity/digest where applicable, runtime/toolchain, environment, per-task status, duration, source/evidence hashes, and explicit blockers.
- A completed run means all cases were attempted and evidence was retained; it does not mean all cases passed.
- Held-out cases are kept separate from development/regression cases. Changing prompts or rubrics creates a new suite hash.
- Mock, fixture, canned, synthetic comparator rows, static file presence, or CI success are not real inference or end-to-end runtime proof.

**Proposed acceptance threshold:** across a preregistered common engineering suite, DW-native must achieve at least the Qwen reference's overall pass rate and remain no more than five percentage points below it in any applicable stage. Each stage must also meet its own absolute correctness and safety gates. Report sample size and uncertainty; a small deterministic suite is evidence only for its stated cases, not general intelligence.

## Nine coordinated stages

| # | Stage | Existing foundation | Upgrade and acceptance gate | Current assessment |
|---|---|---|---|---|
| 1 | Core Runtime & observability | Runtime composition, local health, Brain handler health | One request-to-result lifecycle with correlation, truthful readiness, resource/latency evidence, and restart continuity | Partially implemented; integrated live runtime proof remains required |
| 2 | Inference & model independence | Explicit local loopback provider; no implicit remote fallback | Real local inference provenance, cancellation/timeout evidence, and a native track with zero model calls | Partially implemented; model-quality and full native-independence evidence remain required |
| 3 | Native intelligence & reasoning | Structured problem analysis, conservative bilingual relation parser, typed-IR synthesis | Frozen reasoning/intake cases plus unseen paraphrases; ambiguous inputs must remain explicitly unparsed | Partially implemented; bounded grammar is not general language understanding |
| 4 | Task planning | Deterministic dependency planner and objective graph | Strict input contracts, stable topological ordering, cycle/missing-dependency tests, and inspectable decisions | Improved in this batch; full objective-to-task lifecycle remains required |
| 5 | Engineering execution | Task-scoped patch application, sandbox experiments, explicit path/risk gates | Real generated patch → isolated execution → regression evidence; protected paths and owner gates remain unchanged | Partially implemented; end-to-end generated patch execution is not yet proven |
| 6 | Validation & quality | Language validators, argv-only runner, quality gates, benchmark harness | Reproducible command hashes, duration, explicit timeout/truncation status, executable acceptance and retained reports | Improved in this batch; full multi-language model benchmark still required |
| 7 | Memory, learning & recovery | Append-only journal, consented knowledge, durable task ledger, verified learning, bounded recovery | Aggregate lifecycle observability, restart/restore tests, evidence-bound learning, interruption and recovery acceptance | Improved in this batch; hosted sync and full operational continuity remain separate |
| 8 | Repository intelligence | Inventory, Python dependency/symbol graph, bounded source search | Reverse-dependency impact analysis for changed paths; unknown paths and truncated graphs must remain explicit | Improved: bounded static impact analysis added; semantic ownership and broad language coverage remain open |
| 9 | Autonomous orchestration | Unified Brain, capability registry, objective engine, lifecycle gates | One end-to-end task from intake through planning, authorized execution, validation, evidence verification, and terminal state | Partially implemented; autonomy must not bypass owner authorization or protected operations |

## Changes in this batch

- Benchmark reports now checkpoint atomically before execution and after every task; interrupted runs preserve completed evidence.
- Per-task benchmark duration and generated-source SHA-256 are recorded.
- The task planner validates task/dependency identifiers and completed-state inputs, and does not mutate caller-owned completion sets.
- Native problem analysis validates requirement objects and bounds free-text relation input; ambiguous statements remain unparsed.
- Validation results record command fingerprints, elapsed time, timeout state, output truncation, and aggregate counts while retaining argv-only execution.
- Local health diagnostics expose aggregate task-ledger counts through a read-only SQLite connection; no task contents or evidence payloads are returned.
- Repository impact analysis walks the static dependency graph in reverse to identify direct and transitive dependents of changed files. Unknown changed paths, malformed graph edges, and truncated graphs cannot be reported as complete.
- Local health diagnostics report Brain capability binding coverage separately from inference process health; no remote or production service is probed.

## Protected boundaries

This parity program does not authorize changes to authentication/authorization, privilege boundaries, cryptography/key management, secrets/credentials, CI permissions or runner privileges, production/deployment, hosted D1/data, destructive operations, paid infrastructure, or ENCEP resources. Terminal Runner remains held. Android/device acceptance remains a final consolidated campaign, not an interim test.

## Completion rule

No stage is declared complete from documentation or code presence alone. A stage becomes accepted only after its specific tests and integrated acceptance evidence pass on a recorded commit. The overall parity statement remains **not established** until all nine stages have applicable evidence and the paired benchmark meets the measurement contract above.
