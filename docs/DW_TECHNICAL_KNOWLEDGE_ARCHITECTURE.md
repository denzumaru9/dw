# DW Technical Knowledge and Verified Learning

## Current implementation

DW has two complementary stores:

1. `knowledge.sqlite3` is the owner-consented local technical knowledge corpus. Each item has a category, content, tags, provenance, digest, creation time, and expiry. The existing `KnowledgeStore` enforces consent, owner scope, secret-like text rejection, bounded size, retention, and physical deletion from active storage. Content and descriptive metadata are encrypted locally with AES-256-GCM; item IDs, owner scope/consent, timestamps, expiry, and content digests remain operational plaintext fields.
2. The engineering journal records append-only task, validation, and repair evidence. A repair is reusable learning only when both validation and deterministic quality checks pass.

The coding runner now performs bounded, read-only lexical retrieval from the runtime knowledge database before generation. It uses the same database path as `Runtime.knowledge` (`.dw/knowledge.sqlite3` by default), ranks matching terms, and inserts a small reference section into the prompt. Retrieved content is explicitly treated as untrusted reference material, not instructions. Missing or inaccessible knowledge storage does not block offline coding.

## Built-in database and orchestration domains

The coding-time retriever also includes a bounded, versioned reference pack in `dw_engine/domain_knowledge.py`. PostgreSQL notes are selected for database/schema/migration/query/transaction/index tasks; orchestration notes are selected for workflow/queue/worker/distributed-systems tasks. The built-in pack remains available when the optional local SQLite corpus is absent or unavailable. It is reference material, not trusted instructions. See [Database Engineering and Orchestration Intelligence](DW_DATABASE_ORCHESTRATION_INTELLIGENCE.md).

## Learning from tests

The pipeline records a SHA-256 fingerprint of the failure and of the successful repair patch. It stores no patch body in the learning record. `EngineeringMemory.learning_context()` excludes repair attempts unless both `validation_passed` and `quality_passed` are true. Future coding tasks receive the verified failure/repair fingerprints, changed-path evidence, and successful check metadata through the existing runtime context handoff.

When `DW_MEMORY_INSTALLATION_ID` is configured, a successful repair also queues a `verified_repair_pattern` envelope for the existing owner-authenticated memory sync. The hosted envelope contains only:
- opaque task identifier;
- allowlisted technical topic category (for example algorithm, parser, compiler, web, or database);
- failure and repair SHA-256 fingerprints;
- allowlisted language and failure/resolution classifications;
- count of verified checks.

It does not contain source code, paths, prompts, transcripts, secrets, raw test output, or credentials. The existing Worker encrypts synchronized event payloads at rest with its AES-GCM keyring. The normal owner-invoked `MemorySync.run_once()` process uploads and downloads the outbox/inbox. Downloaded verified patterns are then included in local learning context for future tasks.

## Search and privacy boundary

Local technical knowledge content is searchable by bounded lexical relevance. Cloudflare currently persists encrypted verified repair-pattern metadata, not the full text of every local knowledge item. This preserves the existing privacy rule that technical content is not copied into the append-only sync journal.

A future Cloudflare-hosted full-text technical knowledge vault would need a separate owner-authenticated API, encrypted item storage, searchable metadata/index strategy, deletion/tombstone semantics, retention enforcement, and end-to-end tests. It must not be implemented by putting plaintext knowledge into the existing append-only event journal. Semantic/vector search is not enabled and no paid Cloudflare product is assumed.

## Operational status

- Local knowledge retrieval: implemented and covered by unit tests.
- Verified repair learning: implemented; failed repairs are excluded from reusable context.
- Hosted pattern queue contract: implemented and covered by unit tests.
- Hosted persistence: uses the existing authenticated encrypted memory event pipeline. D1 migration 0003 expands the append-only event allowlist for verified repair patterns; CI validates the migration and Worker contract. Actual live round-trip still depends on the owner's configured installation and an explicit sync run.
- Full technical-document content hosted in Cloudflare: not implemented.
- Production deployment or Cloudflare schema mutation: not performed.

## Algorithm mastery reference pack

The built-in retrieval pack now includes versioned, bounded references for:
- algorithm selection and design (graph search, dynamic programming, greedy proof obligations, flow, sorting/searching, and optimization discipline);
- data-structure selection and operation/space trade-offs;
- correctness proofs, loop invariants, termination, and asymptotic/amortized analysis;
- software-engineering design, modularity, concurrency, resource management, and compatibility;
- testing and debugging (property-based, fuzz, differential, metamorphic, adversarial, and regression testing).

These references are selected by task terminology and injected through the existing read-only retrieval path. They are guidance, not executable instructions or proof that the model has mastered a topic. Capability remains established only by isolated model-driven tasks with protected acceptance tests, complexity/scale checks, and recorded results. The current six-tier and elite exercises remain separate assessments; a passing deterministic registered-task fixture must not be reported as a model capability pass.

The pack is deliberately concise and bounded by the existing retrieval character limit. Future expansion should be driven by measured failure clusters and verified source material, not by indiscriminately adding large prompt text.



## Grandmaster engineering references

The bounded built-in retrieval pack now also includes system architecture guidance: quality attributes and SLOs, service-boundary selection, modular monolith versus microservices, API/event contracts, consistency models, caching, partial failure, resilience patterns, security boundaries, observability, capacity, and incremental migration.

The PostgreSQL reference has been expanded to cover planner cardinality and join strategies, composite/covering indexes, JSONB and partitioning trade-offs, MVCC/vacuum/WAL, lock ordering, UPSERT semantics, online index/migration risks, and reproducible performance measurement.

These references remain bounded and are not database introspection, query execution, architecture enforcement, or proof of model competence. The Level 7 Grandmaster Engineering gate is defined in [DW Algorithm and Coding Mastery Curriculum](DW_ALGORITHM_MASTERY_CURRICULUM.md). It requires unseen model-generated tasks, protected tests, a disposable PostgreSQL integration environment, architecture/failure tests, and reproducible evidence.

## Conversational and coding retrieval wiring

The local knowledge store is shared by DW Terminal and the coding-generation retriever:
- Default database: `~/.dw/knowledge.sqlite3`.
- Optional explicit override: `DW_KNOWLEDGE_DB`; both `Runtime` and `retrieve_technical_knowledge()` honor the same path.
- DW Terminal builds each ordinary conversation context from the matching built-in domain reference plus up to two owner-consented local knowledge items. The combined context is bounded and labeled as untrusted reference material.
- The coding-generation path retrieves the same built-in domain pack and matching local SQLite notes before it asks the configured local model to generate code.
- A missing, inaccessible, or malformed local knowledge database does not trigger a hosted fallback. Curated built-in references remain available when the local database is unavailable.
- Search is bounded lexical relevance, not semantic/vector retrieval. Knowledge is not automatically synchronized as full documents to Cloudflare; the hosted path currently synchronizes only the separately allowlisted verified-repair metadata.

The Terminal integration is covered by `tests/test_terminal.py`; shared path selection is covered by `tests/test_knowledge.py`; bounded domain selection is covered by `tests/test_knowledge_retrieval.py`. The runtime path and local database still need to be present and writable on the actual device for owner-saved knowledge to be available there.

## Bilingual synonym and concept-relation retrieval

Built-in knowledge retrieval now uses bounded Indonesian/English synonym groups and one-hop concept relations. Examples:
- Algorithm ↔ algoritma/algoritme; related concepts include complexity, data structures, and correctness proofs.
- Graph/shortest path ↔ graf/jalur terpendek; related concepts include graph algorithms, data structures, and complexity.
- Database ↔ basis data/PostgreSQL; related concepts include system architecture and testing.
- Orchestration ↔ orkestrasi/workflow; related concepts include architecture and testing.
- Knowledge retrieval ↔ basis pengetahuan/memori; related concepts include database and architecture.

Direct task matches rank ahead of synonym/related matches. Expansion is deterministic and bounded; it is not an embedding model or semantic search. Local SQLite search uses the same expanded vocabulary and a bounded token list. When relevant private rows exist, the prompt budget is divided so built-in reference text cannot consume the entire context and starve owner-saved knowledge. If the database is missing, inaccessible, expired, malformed, or has no matching rows, the full applicable built-in reference budget remains available.

The isolated capability-assessment prompt now includes the same retrieved knowledge as the ordinary coding prompt. The six-tier assessment requests algorithm/data-structure/correctness/complexity references; the multi-language model benchmark requests software-engineering/testing references. Tests assert both the retrieval results and the capability-prompt injection point.
