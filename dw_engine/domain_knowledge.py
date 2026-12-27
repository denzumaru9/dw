"""Curated, versioned algorithmic and engineering reference knowledge for DW.

These notes are bounded engineering references, not executable instructions.
They are deliberately conservative: runtime/database changes require explicit
authorization and environment-specific validation.
"""
from __future__ import annotations

import re

_DOMAIN_KNOWLEDGE = {
    "postgresql": {
        "triggers": (
            "postgres", "postgresql", "sql", "database", "db", "schema",
            "migration", "query", "index", "transaction", "deadlock",
            "connection pool", "row level security", "rls", "explain analyze", "query plan",
        ),
        "content": """PostgreSQL engineering reference (curated baseline):
- Model data with explicit types, primary keys, foreign keys, UNIQUE/CHECK/NOT NULL constraints; choose normalization first and denormalize only for measured reasons.
- Use parameterized queries; never concatenate untrusted values into SQL. Identifiers require a separate allowlist/quoting strategy because bind parameters do not bind identifiers.
- Treat schema changes as versioned migrations. Prefer additive expand/contract changes for rolling deployments; back up and verify rollback strategy before destructive changes. Do not run migrations against production without explicit owner authorization.
- Keep transactions short. Understand READ COMMITTED (default), REPEATABLE READ, SERIALIZABLE, row locks, deadlocks, and retry only serialization/deadlock failures with bounded backoff and idempotent transaction logic.
- Index for measured access paths. Consider B-tree for equality/range/order, GIN for suitable JSONB/array/full-text workloads, and partial/composite indexes where predicates and leading columns match. Indexes add write/storage cost.
- Use EXPLAIN (ANALYZE, BUFFERS) only when execution is safe: ANALYZE executes the statement. Inspect row-estimate errors, scans, joins, sort/hash spills, buffers, and actual-vs-estimated rows.
- Use connection pooling with bounded pool sizes and timeouts; account for per-process pools and PostgreSQL max_connections. Never log credentials or sensitive bind values.
- Apply least-privilege roles. Separate migration owner from runtime role; use Row-Level Security only with tested policies and correct session identity. Test policy behavior as the actual application role.
- Validate with migrations on a disposable test database, integration tests, constraint tests, concurrency tests, and restore drills. SQL parsing or linting alone is not proof of runtime correctness.
- Diagnose plans with estimated-versus-actual cardinality, statistics freshness, selectivity, join order, nested-loop/hash/merge trade-offs, sort and hash spills, and buffer reads. Avoid forcing planner settings before understanding the cause.
- Design composite indexes around leftmost-prefix and predicate/order requirements; evaluate covering indexes and INCLUDE columns against write amplification, visibility-map behavior, and storage. Do not index every column.
- Treat JSONB, arrays, full-text search, partitioning, and materialized views as workload-specific tools. Partition only when pruning/maintenance benefits justify operational complexity; partition keys and unique constraints have PostgreSQL-specific implications.
- Understand MVCC, vacuum/autovacuum, dead tuples, visibility maps, bloat, HOT updates, WAL, checkpoints, replication lag, and connection saturation. Monitor rather than guessing from table size alone.
- Use advisory locks only with a documented lock key and lifecycle. Establish a global lock order where multiple rows/resources are locked; keep transactions short and avoid network calls while holding locks.
- Use UPSERT with an explicit conflict target and concurrency semantics. Sequence/identity values are not gapless business counters. Use RETURNING when the write result is needed.
- For online changes, evaluate CREATE INDEX CONCURRENTLY, lock levels, statement/lock timeouts, long-running transactions, replica impact, and rollback/forward-fix strategy. Concurrent index creation has caveats and cannot run inside a transaction block.
- For performance claims, capture representative data distribution, PostgreSQL version, schema/index definitions, configuration, query parameters, warm/cold cache context, and repeated measurements. Never infer production performance from a tiny fixture.""",
    },
    "orchestration": {
        "triggers": (
            "orchestration", "workflow", "distributed", "queue", "worker",
            "scheduler", "microservice", "microservices", "event driven",
            "retry", "idempotency", "idempotent", "redis", "message broker",
            "dead letter", "saga", "dag", "pipeline", "concurrency",
        ),
        "content": """Workflow orchestration and distributed-systems reference:
- Model workflows as explicit state machines or DAGs with validated inputs, dependencies, bounded concurrency, deadlines, and terminal states. Persist state when work must survive process restarts.
- Assume at-least-once delivery unless the broker explicitly guarantees otherwise. Make handlers idempotent with stable operation keys and durable deduplication; do not promise exactly-once side effects from a queue alone.
- Separate enqueue, execution, acknowledgement, and completion. Acknowledge only after durable success; use bounded retries with exponential backoff and jitter, classify permanent vs transient errors, and route exhausted messages to a dead-letter queue.
- Use transactional outbox/inbox patterns when database commits and message publication must stay consistent. Avoid dual writes without a recovery protocol.
- Set explicit connect/read/overall timeouts, cancellation, leases/visibility timeouts, heartbeat rules, and graceful shutdown. Prevent duplicate workers from performing conflicting side effects.
- Bound queue depth, worker count, payload size, and per-tenant resource use. Apply backpressure rather than unbounded in-memory buffering.
- For multi-service business processes, use a saga with explicit compensating actions; compensation is not a database rollback and may itself fail.
- Instrument correlation/trace IDs, queue age, throughput, retries, dead letters, task duration, and failure classes. Do not put secrets or personal data in message payloads or logs.
- Test crash/restart at each state transition, duplicate delivery, out-of-order events, timeout, partial failure, poison messages, and recovery. Local unit tests do not prove distributed behavior.""",
    },
    "system_architecture": {
        "triggers": (
            "system architecture", "software architecture", "arsitektur sistem",
            "arsitektur perangkat lunak", "architecture decision", "architecture design",
            "distributed systems", "distributed system", "event-driven architecture",
            "event driven architecture", "modular monolith", "microservices architecture",
            "hexagonal architecture", "ports and adapters", "clean architecture",
            "cqrs", "event sourcing", "service boundary", "bounded context",
            "scalability", "high availability", "fault tolerance", "disaster recovery",
            "consistency model", "CAP theorem", "backpressure", "load shedding",
        ),
        "content": """System architecture and design reference (versioned baseline):
- Start with quality attributes and measurable service-level objectives: latency percentiles, throughput, availability, durability, recovery time/objective, security, privacy, cost, and operational capacity. Record assumptions and constraints before selecting a topology.
- Decompose by business capability and ownership of data. Prefer a modular monolith until independent deployment, scaling, team ownership, or fault isolation justify service boundaries. Microservices add network, consistency, deployment, and observability costs.
- Define boundaries with explicit contracts, versioning, validation, timeouts, error taxonomy, authentication, authorization, and idempotency. Keep domain rules independent from transport and persistence adapters.
- Use synchronous request/response for immediate decisions and asynchronous messaging for decoupled work; define delivery guarantees, ordering keys, schema evolution, replay, deduplication, and poison-message handling.
- Model consistency explicitly. Distinguish strong consistency, eventual consistency, read-your-writes, and monotonic reads. Use sagas/outbox/inbox for cross-boundary workflows; never pretend a distributed transaction is a local ACID transaction.
- Apply caching only with a freshness/invalidation policy, bounded memory, stampede protection, and a source-of-truth rule. Treat cache loss as a normal failure mode.
- Design for partial failure: deadlines, cancellation, bounded retries with jitter, circuit breakers, bulkheads, backpressure, load shedding, graceful degradation, and idempotent recovery. Avoid retry amplification.
- Plan stateful scaling, connection budgets, queue capacity, hot keys, tenant isolation, and noisy-neighbor controls. Capacity models must include per-process pools and downstream limits.
- Security architecture includes least privilege, trust boundaries, secret rotation, secure defaults, auditability, data classification, threat modeling, and defense in depth. Never place credentials or sensitive payloads in logs/traces.
- Observability requires correlated structured logs, metrics, traces, SLO/error-budget alerts, and actionable runbooks. Monitor saturation and queue age, not only CPU and request counts.
- Validate architecture with ADRs, dependency diagrams, contract tests, failure injection, load tests, restore drills, and threat-model review. A diagram or design narrative is not operational evidence.
- Prefer reversible decisions and incremental migration. Use expand/contract compatibility, dual-read/write only with reconciliation, and explicit deprecation windows; avoid big-bang rewrites without a justified migration plan.""",
    },
    "algorithm_design": {
        "triggers": (
            "algorithm", "algorithms", "algorithmic", "algoritma", "big-o",
            "complexity", "kompleksitas", "time complexity", "space complexity",
            "dynamic programming", "pemrograman dinamis", "greedy", "backtracking",
            "branch and bound", "divide and conquer", "shortest path", "dijkstra",
            "bellman ford", "minimum spanning tree", "topological sort",
            "max flow", "min cost flow", "matching", "string matching",
            "binary search", "sorting", "searching", "sliding window",
            "two pointers", "prefix sum", "segment tree", "fenwick tree",
            "union find", "disjoint set", "a star", "astar",
        ),
        "content": """Algorithm design reference (versioned foundation):
- Start from a precise contract: input domain, output, constraints, mutation rules, invalid-input behavior, and required optimality. Convert prose into invariants and acceptance cases before choosing an algorithm.
- Select by structure and constraints: sorting/searching for order and lookup; hashing for expected constant-time membership; two pointers/sliding windows for monotone ranges; prefix sums for repeated range aggregates; BFS for unweighted shortest paths; Dijkstra for non-negative weights; Bellman-Ford for negative edges; topological DP for DAGs; union-find for incremental connectivity; Kruskal/Prim for minimum spanning trees.
- Use dynamic programming when subproblems overlap and have optimal substructure. Define state, transition, base cases, evaluation order, and reconstruction separately. Prove that each transition covers all valid choices without omission or duplication.
- Use greedy only with a proof (exchange argument, cut property, matroid structure, or another valid invariant). A plausible local choice is not a correctness argument. Use backtracking with pruning only when constraints make search feasible; state worst-case exponential cost honestly.
- For graph algorithms, define directedness, parallel-edge policy, disconnected components, weight constraints, and cycle behavior. Track visited/finalized states correctly; distinguish reachable from all vertices; use residual reverse edges for flow algorithms.
- For shortest-path and flow problems, verify assumptions before selecting Dijkstra, Bellman-Ford, potentials, or augmenting paths. Never apply Dijkstra to negative reduced/original weights without a valid potential transformation.
- Analyze time and auxiliary space in terms of named input sizes (V, E, n, m). Include preprocessing, sorting, heap operations, recursion depth, and output size. Distinguish worst-case from expected/amortized complexity.
- Optimize only after a correct baseline and measured bottleneck. Prefer a better asymptotic algorithm before micro-optimizations; benchmark representative and adversarial inputs.
- Never hardcode sample outputs, rely on hidden global state, mutate inputs contrary to contract, or weaken protected acceptance tests to make an implementation pass.""",
    },
    "data_structures": {
        "triggers": (
            "data structure", "data structures", "struktur data", "hash map",
            "hash table", "dictionary", "set", "heap", "priority queue",
            "binary tree", "balanced tree", "bst", "avl", "red black tree",
            "trie", "prefix tree", "linked list", "stack", "queue", "deque",
            "graph representation", "adjacency list", "adjacency matrix",
            "segment tree", "fenwick tree", "bit", "union-find",
            "disjoint set", "lru cache", "b-tree", "b+ tree",
        ),
        "content": """Data-structure selection reference:
- Choose a structure from required operations and workload, not familiarity. State expected operation costs and whether they are worst-case, expected, or amortized.
- Arrays/lists provide compact iteration and indexed access; linked lists favor local insertion only when a node reference is already available. Hash maps/sets provide expected O(1) lookup under suitable hashing but have collision and worst-case considerations.
- Heaps provide O(1) peek and O(log n) insertion/removal; they do not provide arbitrary sorted iteration. Balanced search trees provide O(log n) ordered lookup/update; ordinary unbalanced BSTs can degrade to O(n).
- Queues/deques support BFS and sliding-window operations. Stacks support DFS, parsing, and monotonic-stack patterns. Tries suit prefix lookup with memory proportional to stored key characters.
- Adjacency lists use O(V+E) space and suit sparse graphs; adjacency matrices use O(V^2) space and provide O(1) edge lookup, often suitable for dense/small graphs.
- Union-find with path compression and union by rank/size gives near-constant amortized operations (inverse Ackermann bound); it does not support arbitrary edge deletion.
- Segment trees and Fenwick trees support dynamic range aggregates; select based on operation algebra and whether point/range updates are needed.
- For every choice, define duplicate-key behavior, ordering guarantees, iteration stability, memory overhead, and mutation semantics.""",
    },
    "correctness_and_complexity": {
        "triggers": (
            "correctness proof", "proof of correctness", "invariant", "loop invariant",
            "induction", "exchange argument", "amortized analysis", "potential method",
            "complexity analysis", "asymptotic", "big o", "big theta", "big omega",
            "worst case", "average case", "expected complexity", "termination",
            "termination proof", "correctness", "formal verification",
        ),
        "content": """Correctness and complexity discipline:
- Specify preconditions and postconditions. For iterative algorithms, identify initialization, maintenance, and termination of the loop invariant. For recursion, prove base cases and that each recursive call makes progress toward them.
- Use induction for recursive/DP structure; use exchange arguments or cut/cycle properties for greedy and spanning-tree claims; use contradiction carefully for impossibility and optimality.
- Prove termination with a well-founded measure that strictly decreases or a bounded progress measure. A passing finite test suite alone is not a proof.
- Express complexity with input parameters and dominant operations. Include nested loops, recursion trees, sorting, heap operations, graph traversal, and memory retained across states.
- Separate O, Omega, and Theta claims; do not call an expected or amortized bound a worst-case bound. State assumptions about hashing, input distribution, and numeric model.
- Test the proof's assumptions with adversarial examples: duplicates, empty and singleton inputs, disconnected graphs, cycles, zero/negative weights where allowed, overflow boundaries, and maximal constraints.
- If constraints are absent, ask for them or explicitly state the chosen assumptions instead of inventing an optimization target.""",
    },
    "software_engineering": {
        "triggers": (
            "software engineering", "rekayasa perangkat lunak", "clean architecture",
            "solid principles", "solid", "design pattern", "design patterns",
            "object oriented", "oop", "functional programming", "modular design",
            "refactor", "refactoring", "maintainability", "maintainable",
            "concurrency", "parallelism", "thread safety", "race condition",
            "memory management", "resource management", "api contract",
            "code quality", "technical debt", "dependency injection",
        ),
        "content": """Software-engineering implementation standard:
- Keep domain logic separate from I/O, frameworks, persistence, and transport. Define narrow interfaces and explicit data contracts; inject external dependencies at boundaries.
- Prefer cohesive modules, small functions, descriptive names, explicit errors, and immutable values where practical. Avoid hidden global state, speculative abstractions, and unnecessary dependencies.
- Preserve backward compatibility unless a breaking change is explicitly required. Map callers, public symbols, persisted schemas, and side effects before refactoring.
- Treat concurrency as a correctness problem: identify shared mutable state, ownership, synchronization, cancellation, ordering, and failure recovery. Do not assume the GIL or a single-worker deployment makes races impossible.
- Manage resources deterministically: close files/sockets/database connections, bound pools and queues, use deadlines, and make retries idempotent.
- Apply SOLID and design patterns only when they reduce coupling or clarify a real variation point; patterns are tools, not goals.
- Make changes minimal and reviewable. Add regression tests for the root cause, run focused checks first, then the relevant full suite. Report unrun checks honestly.""",
    },
    "learning": {
        "triggers": (
            "machine learning", "deep learning", "training pipeline", "fine-tuning",
            "fine tuning", "model evaluation", "model benchmark", "continual learning",
            "pembelajaran mesin", "pembelajaran berkelanjutan", "pelatihan model",
            "training loop", "checkpoint", "tokenizer", "dataset curation",
            "model registry", "experiment tracking", "knowledge representation",
            "knowledge graph", "research reproduction", "computer science research",
            "riset ilmiah", "model promotion", "catastrophic forgetting", "provenance",
        ),
        "content": """DW learning engineering reference (derived from the six-module learning curriculum):
- Separate six capabilities: (1) training/fine-tuning, (2) model evaluation, (3) information retrieval, (4) continual learning, (5) knowledge representation, and (6) computer-science research. They are connected lifecycle stages, not interchangeable features.
- Training pipeline: validate and deduplicate data; preserve source, license, consent, and dataset version; split train/validation/test before tuning; record tokenizer/model/config/dependency versions; log resource use; save immutable checkpoints; support deterministic resume and rollback. Start with small synthetic or explicitly licensed data when compute is constrained.
- Evaluation: use frozen, versioned suites with held-out data; choose task-appropriate metrics; test instruction following, multi-turn context, coding correctness, robustness, and regressions. Keep native, external-model, and hybrid tracks separate. Report failed tasks, sample size, limitations, and uncertainty; a development-suite score is not generalization evidence.
- Retrieval: combine lexical methods (inverted index, TF-IDF/BM25) with semantic retrieval only when a suitable local embedding model exists. Measure Precision@k, Recall@k, MRR, or nDCG on relevance-labelled queries. Preserve provenance, permission/consent filters, expiry, deletion semantics, and source locations. Retrieval improvement is not weight training.
- Continual learning: collect candidate examples only from consented, quality-labelled experiences; distinguish accepted, rejected, uncertain, synthetic, and untrusted records; remove secrets and unnecessary personal data; deduplicate; retain representative replay examples; evaluate catastrophic forgetting and regressions before considering a candidate model.
- Knowledge representation: define typed entities, concepts, attributes, relations, temporal versions, provenance, confidence, and contradiction handling. Distinguish verified facts from inference, hypothesis, and unresolved conflict. Every important inference should expose its evidence path.
- Computer-science research: state a falsifiable question, assess source quality and license, identify assumptions and limitations, reproduce a baseline, vary one factor at a time, run ablations, record dependencies/configuration, and report failed reproductions rather than hiding them.
- Safe model lifecycle: DATA + CONSENT -> VERSIONED DATASET -> TRAIN/FINE-TUNE -> CHECKPOINT -> HELD-OUT EVALUATION -> RELEASE GATE -> MODEL REGISTRY -> INFERENCE. Failed evaluation means reject/rollback, never silent promotion.
- Memory and learning are different: storing a verified repair or retrieving a note does not change model weights. Promote repair patterns only after regression validation and deterministic quality checks; retain fingerprints/provenance rather than copying source code or secrets into learning records.
- Keep model calls, network access, and external providers explicit per evaluation track. Native acceptance must prove offline operation without hidden fallback. Model output is a proposal, not authorization to run tools or change privileged state.
- Resource policy: estimate CPU/RAM/storage/duration before experiments; enforce bounded batches and output; stop safely when capacity is unavailable. Do not create paid resources or assume unlimited CI/Codespaces compute.
- Evidence for every experiment includes source commit, model/artifact identity and checksum, dataset manifest/license, frozen suite hash, configuration, environment, metrics, logs or bounded evidence references, and rollback status. Never claim a module is implemented merely because it appears in a curriculum.
""",
    },
    "testing_and_debugging": {
        "triggers": (
            "unit test", "unit testing", "integration test", "property-based",
            "property based", "hypothesis testing", "fuzzing", "fuzz test",
            "mutation testing", "regression test", "debugging", "debug",
            "root cause", "edge case", "boundary case", "test coverage",
            "test strategy", "acceptance test", "differential testing",
            "metamorphic testing", "invariant testing", "bug", "bugs",
            "test failure", "failing test", "reproduce failure",
        ),
        "content": """Testing and debugging reference:
- Derive tests from contracts and invariants, not only examples. Cover nominal, boundary, empty, singleton, duplicate, malformed, extreme-size, concurrency, and failure cases.
- Use unit tests for local behavior, integration tests for component contracts, and end-to-end tests for user-visible workflows. Keep protected acceptance tests independent from generated implementation code.
- Property-based tests generate broad input families; fuzzing targets parser/state robustness; differential tests compare independent implementations; metamorphic tests verify relations when exact outputs are hard to obtain.
- Use mutation testing or deliberate fault injection to check whether tests detect meaningful defects. High line coverage does not establish strong assertions.
- For algorithms, compare against a simple trusted oracle on small random inputs, then use stress/adversarial inputs for scale. Validate invariants such as sortedness, conservation, path validity, and input immutability.
- Debug from the earliest incorrect state: reproduce, minimize the failing input, inspect state transitions, form a falsifiable hypothesis, change one cause, and add a regression test.
- Preserve the original failure evidence and classify it accurately: syntax/format, patch precondition, no-op candidate, assertion, runtime exception, timeout, environment, or authorization. Do not label every rejected patch a context mismatch.
- Keep model-generated code untrusted until syntax, static checks, tests, and any required runtime/security checks pass. A timeout, skipped test, missing compiler, or unavailable model is not a pass.""",
    },
    "debugging_methodology": {
        "triggers": (
            "debug", "debugging", "debugger", "bug", "bugs", "defect",
            "diagnose", "diagnosis", "diagnostic", "root cause", "root-cause",
            "traceback", "stack trace", "exception", "runtime error", "syntax error",
            "error log", "logs", "log analysis", "failing test", "test failure",
            "reproduce", "reproduction", "minimal reproduction", "regression",
            "bisect", "fault isolation", "state transition", "race condition",
            "hang", "deadlock", "crash", "segfault", "memory leak",
            "candidate", "no-op", "noop", "patch rejection", "patch rejected",
            "validator rejection", "generation failure", "patch context mismatch",
            "tidak ada perubahan", "tidak berubah", "penolakan patch",
            "perbaiki bug", "kesalahan", "galat", "lacak error", "telusuri error",
            "akar masalah", "penyebab utama", "jejak stack", "log error",
            "uji gagal", "reproduksi bug", "perbaikan bug", "kerusakan",
        ),
        "content": """DW debugging methodology — evidence-first root-cause playbook:
1. Establish the symptom precisely. Record expected vs actual behavior, exact command/request, exit code, timestamp, environment, relevant version/commit, and the first meaningful error. Redact credentials and personal data before retaining logs.
2. Reproduce before editing. Use the smallest safe deterministic reproduction; preserve the failing input and environment. If it is intermittent, repeat with correlation IDs and record frequency rather than claiming a deterministic cause.
3. Find the earliest incorrect state. Trace the call path from entry point through inputs, transformations, state changes, I/O boundaries, and output. Compare the last known-good state with the first bad state; inspect the responsible invariant, not only the final stack frame.
4. Classify evidence without conflating categories: parse/format failure; invalid patch precondition; no-op or out-of-scope candidate; failed assertion/contract; runtime exception; timeout/performance; dependency/environment; concurrency/distributed-state; or authorization/security block. A no-op candidate is not a patch-context mismatch. An unavailable tool is not a code defect.
5. Form one falsifiable hypothesis at a time. State the evidence that supports it, what observation would disprove it, and the smallest experiment that distinguishes it from alternatives. Avoid changing several variables at once.
6. Localize efficiently. Read the complete relevant traceback and nearby source; inspect callers and data contracts; add temporary diagnostics only when safe; use binary search/git bisect for regressions; inspect diffs and dependency versions. Do not dump secrets, entire environments, or private user data into logs.
7. Minimize the failure. Reduce inputs, steps, concurrency, and involved modules while preserving the symptom. For algorithm bugs, compare against a simple trusted oracle on small inputs and check invariants after each transition. For distributed bugs, inspect ordering, retries, idempotency keys, leases, clocks, and partial failures.
8. Repair the cause with the smallest compatible change. Preserve public contracts and unrelated behavior. Do not suppress exceptions, weaken assertions, loosen security, increase timeouts blindly, or rewrite broad modules to hide symptoms.
9. Prove the repair. Add a regression test that fails before and passes after; run the narrow test first, then relevant integration/acceptance checks. Include boundary, invalid, duplicate, concurrency, and recovery cases appropriate to the defect. Re-run the original reproduction.
10. Report evidence honestly: root cause (confirmed or still a hypothesis), changed files/behavior, tests actually run and results, tests not run, residual risks, and rollback/recovery considerations.
- Retry rule: each repair attempt must differ materially and explain which evidence invalidated the previous attempt. Never repeat an identical patch or claim progress from a new prompt alone.
- Tool discipline: prefer existing repository-declared tools and read-only inspection first. Do not install dependencies, contact production systems, mutate databases, rotate secrets, deploy, or incur costs without explicit authorization.
- Knowledge quality: promote a repair pattern into reusable knowledge only after a regression test or independent reproduction verifies it. Store provenance, version, scope, and expiry; never learn from unverified model guesses.""",
    },}



# Bilingual synonym groups and one-hop concept relations improve recall while
# keeping retrieval deterministic, bounded, and auditable.
_CONCEPT_GROUPS = {
    "algorithm": ("algorithm", "algorithms", "algorithmic", "algoritma", "algoritme", "algoritmik"),
    "complexity": ("complexity", "big-o", "big o", "time complexity", "space complexity",
                   "kompleksitas", "kompleksitas waktu", "kompleksitas ruang", "analisis asimtotik"),
    "data_structure": ("data structure", "data structures", "struktur data", "struktur-struktur data"),
    "correctness": ("correctness", "proof of correctness", "loop invariant", "invariant",
                    "pembuktian kebenaran", "bukti kebenaran", "bukti kebenaran algoritma"),
    "graph": ("graph", "graphs", "graf", "shortest path", "jalur terpendek",
              "lintasan terpendek", "dijkstra", "bellman-ford", "minimum spanning tree"),
    "dynamic_programming": ("dynamic programming", "dp", "pemrograman dinamis", "program dinamis"),
    "database": ("database", "databases", "basis data", "pangkalan data", "db",
                 "postgresql", "postgres", "sql"),
    "orchestration": ("orchestration", "orkestrasi", "workflow", "alur kerja",
                      "job queue", "message queue", "antrian pekerjaan"),
    "architecture": ("architecture", "arsitektur", "rancangan sistem", "desain sistem",
                     "system design", "arsitektur perangkat lunak"),
    "testing": ("testing", "test", "tests", "pengujian", "uji", "tes",
                "fuzzing", "property-based"),
    "learning": ("learning", "machine learning", "deep learning", "training", "fine-tuning", "model evaluation", "continual learning", "pembelajaran", "pelatihan model", "dataset", "checkpoint", "knowledge graph", "riset ilmiah"),
    "debugging": ("debugging", "debug", "debugger", "bug", "bugs", "diagnose",
                  "diagnosis", "root cause", "traceback", "stack trace", "error log",
                  "log analysis", "fault isolation", "reproduce", "reproduction",
                  "perbaiki bug", "kesalahan", "galat", "lacak error", "telusuri error",
                  "akar masalah", "penyebab utama", "jejak stack", "log error",
                  "uji gagal", "reproduksi bug"),
    "knowledge_retrieval": ("knowledge retrieval", "retrieval", "knowledge base",
                             "basis pengetahuan", "pencarian pengetahuan", "memory", "memori"),
    "security": ("security", "keamanan", "authentication", "autentikasi",
                 "authorization", "otorisasi", "permission", "izin akses"),
}
_CONCEPT_RELATIONS = {
    "algorithm": ("complexity", "data_structure", "correctness"),
    "graph": ("algorithm", "data_structure", "complexity"),
    "dynamic_programming": ("algorithm", "correctness", "complexity"),
    "database": ("architecture", "testing"),
    "orchestration": ("architecture", "testing"),
    "knowledge_retrieval": ("database", "architecture"),
    "learning": ("testing", "knowledge_retrieval", "architecture"),
    "debugging": ("testing", "architecture"),
    "security": ("architecture", "testing"),
}


def _contains_phrase(text: str, phrase: str) -> bool:
    return bool(re.search(
        r"(?<![a-z0-9_])" + re.escape(phrase.lower()) + r"(?![a-z0-9_])",
        text,
    ))


def expand_knowledge_query(task: str) -> str:
    """Expand bilingual synonyms and one-hop related concepts."""
    normalized = re.sub(r"\s+", " ", task.lower()).strip()
    matched = {
        concept for concept, aliases in _CONCEPT_GROUPS.items()
        if any(_contains_phrase(normalized, alias) for alias in aliases)
    }
    related = {
        neighbor for concept in matched
        for neighbor in _CONCEPT_RELATIONS.get(concept, ())
    }
    # Preserve aliases for concepts stated by the task before adding related
    # concepts, so a bounded downstream token budget does not discard the
    # most discriminative synonyms.
    ordered_concepts = sorted(matched) + sorted(related - matched)
    terms = []
    for concept in ordered_concepts:
        terms.extend(_CONCEPT_GROUPS[concept])
    unique_terms = list(dict.fromkeys(terms))
    return normalized + (" " + " ".join(unique_terms) if unique_terms else "")


def retrieve_domain_knowledge(task: str, *, max_chars: int = 3500) -> str:
    """Return bounded domain notes using direct, synonym, and related-concept matches."""
    if not isinstance(task, str) or not task.strip():
        return ""
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 500 <= max_chars <= 8000:
        raise ValueError("max_chars must be between 500 and 8000")
    lowered = re.sub(r"\s+", " ", task.lower()).strip()
    expanded = expand_knowledge_query(task)
    selected = []
    for domain, item in _DOMAIN_KNOWLEDGE.items():
        direct = sum(1 for term in item["triggers"] if _contains_phrase(lowered, term))
        expanded_matches = sum(1 for term in item["triggers"] if _contains_phrase(expanded, term))
        score = direct * 4 + max(0, expanded_matches - direct)
        if score:
            selected.append((score, domain, item))
    selected.sort(key=lambda item: (-item[0], item[1]))
    output = ""
    for _, domain, item in selected:
        block = f"\n[BUILT-IN DOMAIN REFERENCE: {domain}; version=2]\n{item['content']}\n"
        remaining = max_chars - len(output)
        if remaining <= 0:
            break
        output += block[:remaining]
        if len(block) > remaining:
            break
    return output
