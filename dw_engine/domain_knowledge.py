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
