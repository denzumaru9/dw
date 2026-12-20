# DW Audit & Rebuild Work Log

## Scope and operating rules
- Target: standalone repository `denzumaru9/dw`; no legacy roadmap or application assumptions are imported.
- Owner's rebuild order: DW Core Runtime; Repository Intelligence; Task Planning & Execution Engine; Validation Engine; Review & Quality Assurance; Engineering Memory & Recovery; GitHub Integration; Autonomous Operation.
- Roadmap remains empty until the owner accepts a new roadmap. This file is an implementation record, not roadmap authorization.
- Removed inherited 31-phase assumptions from dispatcher and phase-acceptance memory; future roadmap phase counts are data-driven and must be contiguous from phase 0; phase acceptance metadata accepts any non-negative phase number.
- No paid services, external AI fallback, secret access, deployment, or automatic merge are introduced.

## Baseline audit (2026-12-20)
- Main baseline: `174998c4e3ac9117248401e378e7649cfd44db49`.
- Nine large top-level Python modules, two GitHub workflows, eight test modules, and reset roadmap/task-state metadata.
- Baseline main deterministic-worker CI succeeded; the previous standalone PR had 102 passing unit tests. These are baseline results, not proof of a complete autonomous lifecycle.
- Findings: ~39 KB combined runner responsibilities; exact-text deterministic edits; reviewer input truncation at 30 KB; missing shared contracts; JSON-oriented memory; recovery diagnosis not tied to a controlled retry state machine; GitHub write orchestration coupled to workflows; remote Ollama installer not pinned/verified.
- Security boundaries: no external target repository, token expansion, secret access, external model fallback, remote deployment, or merge is authorized by this work.

## Implemented
- Core runtime package with typed task/run/result contracts and composition root.
- Repository intelligence: bounded inventory, language counts, symlink-safe traversal, ignored build/vendor directories, and manifest-based Python/Node/Rust/Go/Gradle/Maven toolchain detection. Suggested commands are reported, never auto-executed.
- Task planning: deterministic topological ordering, unknown dependency rejection, duplicate-ID rejection, and cycle detection.
- Task execution: task-level allowed path patterns; no execution when paths are not explicitly authorized; high/critical risk also requires a separate explicit authorization.
- Patch engine: existing-file-only writes, SHA-256 preconditions, bounded file/byte counts, atomic replacement, and rollback attempt.
- Validation: argv-only subprocess execution with `shell=False`, confined working directories, timeouts, and bounded returned output.
- Review QA: exact changed-file coverage; missing/extra/duplicate path evidence fails closed; findings prevent approval. The legacy independent reviewer now includes workflow/lockfile changes and refuses oversized diffs rather than silently truncating them; exact path enumeration is required for approval.
- Deterministic quality gate: checks high-confidence credential patterns, conflict markers, Python AST syntax, subprocess shell=True, and test-path evidence for source changes.
- Legacy patcher path safety: all source targets now reject symlinked parent components, including symlinks that point back inside the repository.
- Engineering memory: append-only SQLite WAL journal with FULL synchronous mode and hash-chain verification; bounded idempotent migration preserves legacy JSON records and metadata.
- Recovery: finite retry policy; high/critical risk escalates; exhausted attempts block; decisions are journaled by the runtime.
- GitHub integration: deterministic PR plan generation and stable idempotency keys without credentials or network writes in the core module.
- Autonomous operation: explicit state machine gates task authorization, path authorization, validation, review, required checks, merge authorization, and separate deployment authorization.
- CLI: read-only repository/toolchain discovery and engineering-memory integrity verification.
- Focused regression tests added for each deterministic subsystem.

## Verification
- First foundation commit `a1d04514f99679aea3011bb2e61e4506032e4254`: GitHub Actions PR validation passed (compile, complete unittest suite, legacy deterministic repository validator).
- Expanded commit `58f1b45055bbd97c48a1d25439c37f6569a407b7`: CI run queued/in progress at time of this note; final result to be appended after completion.
- New package is a foundation integrated through `Runtime`; legacy top-level worker/workflow entrypoints are not yet fully migrated. No end-to-end task-to-PR lifecycle has been claimed.

## Remaining rebuild work
- Migrate legacy runner and dispatcher to the new runtime contracts while preserving compatibility. The dispatcher phase-count assumption is now data-driven; remaining legacy execution integration is still pending.
- Improve repository intelligence with dependency and symbol graphs, package-manager lockfile analysis, and per-project validation policy.
- Add isolated worktree execution and crash-safe transaction recovery.
- Replace reviewer truncation with complete-diff chunking, deterministic security policy checks, and provenance.
- Migrate existing JSON engineering memory and recovery agent to the hash-chained journal.
- Split GitHub workflow permissions by responsibility, pin and verify model-runtime provisioning, and add idempotent PR/update handling.
- Run a disposable-fixture end-to-end task-to-PR lifecycle without auto-merge or deployment.
