"""Curated, versioned PostgreSQL and orchestration reference knowledge for DW.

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
            "connection pool", "row level security", "rls", "explain",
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
- Validate with migrations on a disposable test database, integration tests, constraint tests, concurrency tests, and restore drills. SQL parsing or linting alone is not proof of runtime correctness.""",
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
}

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
    "testing_and_debugging": {
        "triggers": (
            "unit test", "unit testing", "integration test", "property-based",
            "property based", "hypothesis testing", "fuzzing", "fuzz test",
            "mutation testing", "regression test", "debugging", "debug",
            "root cause", "edge case", "boundary case", "test coverage",
            "test strategy", "acceptance test", "differential testing",
            "metamorphic testing", "invariant testing",
        ),
        "content": """Testing and debugging reference:
- Derive tests from contracts and invariants, not only examples. Cover nominal, boundary, empty, singleton, duplicate, malformed, extreme-size, and failure cases.
- Use unit tests for local behavior, integration tests for component contracts, and end-to-end tests for user-visible workflows. Keep protected acceptance tests independent from generated implementation code.
- Property-based tests generate broad input families; fuzzing targets parser/state robustness; differential tests compare independent implementations; metamorphic tests verify relations when exact outputs are hard to obtain.
- Use mutation testing or deliberate fault injection to check whether tests detect meaningful defects. High line coverage does not establish strong assertions.
- For algorithms, compare against a simple trusted oracle on small random inputs, then use stress/adversarial inputs for scale. Validate invariants such as sortedness, conservation, path validity, and input immutability.
- Debug from the earliest incorrect state: reproduce, minimize the failing input, inspect state transitions, form a falsifiable hypothesis, change one cause, and add a regression test.
- Keep model-generated code untrusted until syntax, static checks, tests, and any required runtime/security checks pass. A timeout, skipped test, missing compiler, or unavailable model is not a pass.""",
    },


def retrieve_domain_knowledge(task: str, *, max_chars: int = 3500) -> str:
    """Return only domain notes whose trigger terms occur in the task."""
    if not isinstance(task, str) or not task.strip():
        return ""
    if isinstance(max_chars, bool) or not isinstance(max_chars, int) or not 500 <= max_chars <= 8000:
        raise ValueError("max_chars must be between 500 and 8000")
    lowered = task.lower()
    selected = []
    for domain, item in _DOMAIN_KNOWLEDGE.items():
        if any(re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", lowered)
               for term in item["triggers"]):
            selected.append(f"\n[BUILT-IN DOMAIN REFERENCE: {domain}; version=1]\n{item['content']}\n")
    output = ""
    for block in selected:
        if len(output) + len(block) > max_chars:
            break
        output += block
    return output
