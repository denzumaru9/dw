# ADR: Owner-consented local knowledge storage

- Status: implementation in progress; acceptance NOT RUN.
- Scope: Fase 5 knowledge lifecycle integration for the local DW Runtime and authenticated Terminal responder.
- Storage: a dedicated SQLite database beside the local engineering-memory journal. Database and WAL/SHM files are restricted to owner-only filesystem permissions. Knowledge content is deliberately kept out of the append-only engineering journal; the journal receives item IDs, provenance metadata, retention metadata, and SHA-256 digests only.
- Consent: the owner must issue the explicit `/remember` command. The Runtime API also requires `owner_consented=True`; the default is false.
- Provenance: every item requires a bounded category and source/provenance string. Tags and a content digest are retained for traceability.
- Retrieval: `/recall` uses bounded literal-token matching, optional category filtering through the Runtime API, and a maximum of five Terminal results. It is not semantic/vector retrieval.
- Retention: default 90 days, owner-selectable 1–365 days through the Runtime API. Expired records are pruned before new storage and can be pruned explicitly.
- Deletion: `/forget <id>` removes the active row, enables SQLite secure-delete for the connection, and truncates the WAL. The append-only journal retains only the item ID and digest. This does not guarantee erasure from external snapshots, filesystem backups, storage remanence, or copies outside this database.
- Export: bounded Runtime export is available to a trusted local caller; no public endpoint or workflow upload is added.
- Security limits: secret-like patterns are rejected. This is filesystem permission protection, not encryption at rest. Do not store credentials, private keys, or highly sensitive personal data. A future encrypted-at-rest adapter and independently reviewed privacy lifecycle are still required before broader use.
- Operational limits: hosted GitHub Actions runners use ephemeral storage and do not gain durable knowledge continuity from this local adapter. No D1, Worker, DO, external service, paid provider, or ENCEP resource is changed.
- Validation: tests, build, CI, security review, deletion/recovery drills, and device acceptance remain NOT RUN until all roadmap implementation is complete, per owner instruction.
