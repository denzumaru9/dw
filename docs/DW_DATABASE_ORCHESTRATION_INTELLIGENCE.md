# DW Database Engineering and Orchestration Intelligence

## Scope

PostgreSQL engineering and workflow orchestration are first-class technical knowledge domains in DW. They complement the existing language validators and verified-repair memory. The initial built-in reference pack is versioned in `dw_engine/domain_knowledge.py` and retrieved automatically by `retrieve_technical_knowledge()` when task language matches a domain trigger.

## PostgreSQL domain

The reference covers relational modeling, constraints, parameterized SQL, migration safety, transaction isolation, locking/deadlocks, index selection, query-plan analysis, pooling, least privilege, Row-Level Security, integration testing, and restore/concurrency checks. The expanded engineering depth also covers MVCC, vacuum/autovacuum, WAL/checkpoints, cardinality estimates, join strategies, composite/covering indexes, JSONB and partitioning trade-offs, advisory-lock discipline, UPSERT concurrency, online index creation, replication lag, and reproducible performance measurement.

Important safety distinctions:

- SQL syntax/lint checks do not prove query semantics or production behavior.
- `EXPLAIN ANALYZE` executes a statement; it must not be run against an unsafe production target.
- Schema migrations and destructive DDL require explicit authorization and a tested recovery plan.
- Migration tests should use a disposable database and the same relevant roles/policies as the application.

## System architecture domain

A separate built-in architecture reference covers quality attributes and SLOs, service boundaries, modular monolith versus microservices, API and event contracts, consistency models, caching, partial failures, resilience patterns, capacity planning, threat modeling, observability, and incremental migration. It is design guidance, not a substitute for architecture decision records, contract tests, failure injection, or production readiness evidence.

## Orchestration domain

The reference covers state machines/DAGs, durable workflow state, queue semantics, idempotency, retry/backoff, dead-letter handling, transactional outbox/inbox, timeouts, cancellation, leases, graceful shutdown, backpressure, sagas, observability, and distributed failure testing.

Important correctness distinctions:

- Queue delivery is commonly at-least-once; handlers must tolerate duplicates.
- Exactly-once side effects must not be claimed from queue delivery semantics alone.
- Acknowledgement should follow durable completion.
- Compensation in a saga is a new operation, not a rollback of distributed history.

## Automatic retrieval

The coding prompt retrieves domain notes when relevant terms appear in the task. Built-in notes remain reference data, not executable instructions. They are bounded by the same technical-knowledge context budget and are supplied alongside owner-consented local knowledge. Missing local SQLite knowledge does not disable the built-in pack.

## Verification

`tests/test_knowledge_retrieval.py` verifies PostgreSQL, orchestration, algorithm, software-engineering, and system-architecture references are available without a pre-populated database, and that unrelated tasks do not receive irrelevant domain material. Advanced PostgreSQL checks assert retrieval of MVCC, online index creation, and planner-cardinality guidance.

## Current limitations

This is a curated baseline, not a live PostgreSQL server, production schema inspector, workflow runtime, or distributed-systems simulator. Runtime validation still depends on a disposable test database, available broker/worker infrastructure, integration tests, and explicit authorization. The pack does not provision or connect to Cloudflare, PostgreSQL, Redis, or any paid service.
