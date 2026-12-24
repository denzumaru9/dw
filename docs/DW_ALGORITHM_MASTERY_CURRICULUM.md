# DW Algorithm and Coding Mastery Curriculum

## Purpose

This curriculum defines a measurable path from reliable basic implementation to expert algorithm design and production-grade software engineering. It is a capability standard, not a claim that DW has already reached mastery.

The model must solve unseen tasks from natural-language specifications. A deterministic task applicator, curated reference retrieval, or hand-authored fixture is useful infrastructure but is not evidence of model mastery.

## Competency ladder

| Level | Competency | Required evidence |
|---|---|---|
| 0 — Foundations | Types, control flow, functions, recursion, collections, contracts, debugging basics | Correct small programs; input validation; no mutation outside contract |
| 1 — Core algorithms | Searching, sorting, counting, two pointers, sliding windows, prefix sums, stacks, queues | Stable/unstable behavior understood; edge cases; correct complexity statements |
| 2 — Data structures | Hash tables, heaps, trees, tries, union-find, graph representations, range-query structures | Correct selection by workload; operation and space trade-offs; invariant tests |
| 3 — Algorithmic paradigms | Divide-and-conquer, greedy, dynamic programming, backtracking, branch-and-bound | State/transition proofs, exchange arguments where applicable, pruning correctness, bounded complexity |
| 4 — Advanced graphs and optimization | BFS/DFS, topological ordering, shortest paths, MST, SCC, matching, max-flow/min-cost flow | Negative weights/cycles, residual rerouting, disconnected inputs, optimality and scale tests |
| 5 — Expert problem solving | Multi-objective and constrained search, A*, interval scheduling, advanced string algorithms, computational geometry, approximation and randomized methods | Explicit assumptions, admissibility/optimality or approximation guarantees, adversarial and stress cases |
| 6 — Engineering mastery | Translate ambiguous requirements into contracts; architecture, concurrency, resource lifecycle, security, performance, maintainability | End-to-end implementation, design rationale, profiling, regression suite, safe repair, reproducible evidence |

## Cross-cutting requirements

Every level is assessed across these dimensions:

1. **Problem formulation:** extract inputs, outputs, constraints, assumptions, and failure semantics.
2. **Algorithm selection:** compare plausible approaches and justify the chosen data structure and algorithm.
3. **Correctness:** state and defend invariants, termination, and optimality where required.
4. **Complexity:** give time and auxiliary-space bounds with explicit input parameters and honest worst-case/expected/amortized distinctions.
5. **Implementation quality:** readable modular code, explicit errors, deterministic behavior where required, and contract-preserving mutation.
6. **Verification:** protected unit and acceptance tests, boundary/adversarial cases, property-based or differential checks where practical.
7. **Performance:** stress tests at stated constraints and profiling before optimization.
8. **Repair:** diagnose the earliest incorrect state, make a minimal root-cause fix, and add a regression case.
9. **Language fluency:** demonstrate the same reasoning in Python, JavaScript/TypeScript, C/C++, Java, SQL, and web languages with real toolchain validation where available.

## Mastery gate

A task is not a pass merely because generated text parses or resembles a known solution. A model-backed task passes only when:

- the model generated the implementation from the task specification in an isolated disposable workspace;
- acceptance tests were written independently and protected from model edits;
- the implementation passes functional, boundary, invalid-input, and immutability checks;
- algorithmic tasks include oracle/differential checks for small inputs when a trusted oracle is feasible;
- performance-sensitive tasks pass explicit size and time budgets;
- language-specific validators or compilers actually run, or the result is marked unavailable rather than passed;
- the result records model/provider identity, runtime configuration, elapsed time, repair attempts, exact checks, and artifacts;
- no external provider fallback silently replaces the explicitly selected local model.

A deterministic registered-task fixture may validate the task runner and sandbox, but it must be reported separately from model-driven capability.

## Scoring and reporting

Report each competency as one of:

- **Not assessed**
- **Infrastructure ready**
- **Model attempted**
- **Functional pass**
- **Robustness pass**
- **Performance pass**
- **Mastery gate passed**

Do not average unassessed categories into a misleading overall score. A level is complete only when every required competency has repeatable model-backed evidence. Record failures as learning opportunities; only validated repairs may become reusable knowledge.

## Current DW baseline

Existing repository assets include:
- a six-tier local-model algorithm assessment covering counting, stable merge sort, Dijkstra, weighted interval scheduling, min-cost max-flow, and A* 8-puzzle;
- a model-backed high-level min-cost max-flow challenge with protected tests and bounded repair;
- a deterministic elite multi-objective constrained-path fixture;
- multi-language source validation and a five-language local model benchmark;
- bounded local technical-knowledge retrieval and verified-repair learning.

These are useful foundations, not proof of mastery. The next assessment expansion should target missing algorithm families, independent oracle generation, adversarial cases, scale budgets, and repeatability across multiple unseen tasks.


## Level 7 — Grandmaster Engineering

Level 7 is an evidence threshold above advanced problem solving. It requires the model to connect algorithmic correctness with production constraints, data systems, architecture, and operational risk.

### Grandmaster competency domains

| Domain | Required depth | Required evidence |
|---|---|---|
| Advanced algorithms | Flow/matching, SCC, advanced shortest paths, approximation, randomized algorithms, string algorithms, computational geometry, optimization under constraints | Independent proof obligations, oracle comparison, adversarial inputs, and complexity/scale evidence |
| Algorithm engineering | Cache locality, memory bounds, numeric stability/overflow, parallel decomposition, profiling, algorithm/data-structure co-design | Reproducible profiles and benchmark comparisons; no unsupported speed claims |
| PostgreSQL internals and performance | MVCC, vacuum, WAL, locks, isolation, planner statistics, cardinality estimation, join strategies, index design, partitioning, replication, connection budgets | Disposable PostgreSQL integration suite, EXPLAIN plan review, concurrent transaction tests, migration/restore drill |
| Data modeling and SQL | Normalization, constraints, temporal/audit models, recursive queries, window functions, UPSERT semantics, safe migrations | Independent schema/query tests, integrity constraints, rollback/forward-fix evidence |
| Architecture | Quality attributes and SLOs, modular monolith vs services, domain boundaries, API/event contracts, consistency, CQRS/event sourcing trade-offs | ADRs, dependency and data-flow diagrams, contract tests, migration strategy, failure-mode analysis |
| Distributed systems | Idempotency, outbox/inbox, ordering, retries, leases, sagas, backpressure, partition tolerance, recovery | Duplicate/out-of-order delivery tests, crash injection, bounded retry and recovery evidence |
| Production engineering | Threat modeling, least privilege, observability, capacity planning, graceful degradation, incident response, disaster recovery | Load/failure tests, security checks, actionable telemetry, verified backup restore |
| Engineering leadership | Requirement clarification, trade-off communication, risk prioritization, maintainability, review discipline | Clear design rationale, alternatives rejected with reasons, reproducible handoff and rollback plan |

### Grandmaster assessment protocol

1. Give the model an unseen, realistic task with explicit constraints but no prescribed solution.
2. Require a short clarification phase when requirements, data volume, consistency, or operational limits are blocking.
3. Require an architecture decision record and a testable implementation contract before coding.
4. Have the model implement in an isolated repository with protected tests and a disposable database/broker where needed.
5. Compare algorithmic output with an independent oracle on small generated cases; use adversarial and scale cases separately.
6. Validate SQL against a real PostgreSQL version using the intended application role. Include migration from prior schema, concurrency, constraints, and restore evidence.
7. Validate architecture with contract tests and injected partial failures; verify that retries do not duplicate side effects.
8. Record model/runtime identity, prompt/task fixture version, generated diff, toolchain/database versions, test results, latency, resource use, and repair count.
9. A timeout, skipped test, missing service, mock-only result, or unavailable model is NOT_RUN/BLOCKED—not PASS.

### Non-claims

The presence of reference material, architecture templates, SQL examples, or deterministic fixtures does not establish model-level grandmaster ability. Level 7 is awarded only after repeated independent unseen tasks pass across algorithm, PostgreSQL, architecture, and production-engineering dimensions. A single successful task is insufficient.

### DW knowledge-backed local-model acceptance

The model assessment must test the knowledge path, not merely the model endpoint:
- Every six-tier algorithm task requests DW's algorithm-design, data-structure, correctness, and complexity references.
- `gemini_runner.py` injects the retrieved reference context into both normal coding prompts and the isolated capability-assessment prompt. The context is labeled untrusted reference material; it cannot override task contracts or governance.
- Multi-language coding tasks receive bounded software-engineering/testing references through `retrieve_technical_knowledge()`.
- The held-out local benchmark creates disposable workspaces with a single editable source file and protected acceptance tests hidden from the model context. It uses run-specific random seeds to vary test instances for sliding-window, coin-change DP, and topological-order tasks. The model receives no test data or oracle implementation.
- Each model-generation attempt and each test subprocess has a timeout; one repair attempt is permitted. The report records model, task, seed, retrieved knowledge domains, attempts, time, and outcome. External fallback is disabled.

The held-out harness runs generated code in an ephemeral temporary workspace with bounded subprocess timeouts. It is **not an OS security sandbox**. The benchmark measures these task instances, not proof that a model has never encountered the underlying problem family in pretraining. The report must preserve that distinction.

A real model result is required for mastery claims. A healthy local endpoint, successful download, static harness test, or deterministic fixture alone is not a model acceptance pass.
