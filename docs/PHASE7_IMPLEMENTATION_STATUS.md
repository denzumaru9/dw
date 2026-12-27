# Phase 7 Phone-First implementation status

This file records implementation evidence without changing formal phase acceptance metadata.

## Implemented on the Phase 7 working branch

- Added a native Android offline Core entry screen reachable before and after gateway login.
- Added a deterministic command planner for explicit `/status` and `/help` commands. Natural-language requests are not answered with fabricated text; they remain `NEEDS_INPUT` until a real local inference engine exists.
- Added Kotlin task lifecycle contracts, bounded retry/error classifications, capability registry, fail-closed policy gate, and an allowlisted capability executor with no shell/process capability.
- Added evidence digest creation and task-bound evidence verification for deterministic command results.
- Added a SQLite task ledger with idempotency key, risk, approval flag, lifecycle state, attempts, error kind, evidence reference, schema migration, and compare-and-set transitions.
- On process restart, previously running tasks are marked `FAILED/worker_interrupted`; they are not silently replayed.
- Added fail-closed recovery decisions: only known transient failures with evidence and side-effect-free work can be considered for retry; high-risk work requires Owner control.
- Added bounded owner-selected GGUF import into app-private storage, SHA-256 integrity calculation, GGUF magic validation, storage/RAM/ABI preflight, and conservative thread/context recommendations.
- Added a provider-neutral local inference interface. The explicit unavailable provider documents that no native Android GGUF engine is present yet.
- Moved SQLite reads/writes off the Compose UI thread.
- Existing gateway chat and in-app updater remain present.
- APK packaging is now manual-dispatch only. Full diagnostics run on main pushes or manual dispatch; PR updates do not start the long diagnostics campaign. No APK is built for each component or PR.

## Important limitations / acceptance still pending

- Native llama.cpp/JNI (or another real offline Android inference runtime) is not integrated. Importing and preflighting a GGUF file is not model loading and does not prove inference.
- Full Python-to-Kotlin Brain parity, goal graph, conversation coordinator, richer planning, task validation, checkpoint snapshots, durable recovery replay, and memory/knowledge repository remain incomplete.
- Current task content is stored in the Core SQLite database without a dedicated Core-memory encryption adapter. This is not production-ready; cryptographic implementation remains separately approval-gated.
- The store is SQLiteOpenHelper, not yet Room. Migration and repository tests remain required.
- No Vivo Y16 inference/resource/cancellation/process-death acceptance has been run.
- The updater's release-manifest path has not been proven against a signed release. Same-signature upgrade requires an Owner-controlled signing identity and release authorization; no signing key or secret was created.
- Android source/unit tests have not yet been rerun after the last source edits. The earlier CI failure was a Compose `weight` import error; the invalid import has been removed. Per the Owner's build policy, no repeat APK build is being started during implementation.

## Phase status

Phase 7 remains `IN_PROGRESS`. `accepted_phases` remains unchanged. This implementation status is not device acceptance and is not a completion claim.

## Final build policy

1. Finish implementation first.
2. Run one consolidated validation campaign (Python regression, Android unit tests, instrumentation compilation/tests where possible, contract checks, updater checks).
3. Only after validation passes, dispatch the Android workflow once to build and upload one APK artifact.
4. Perform the physical Vivo Y16 acceptance campaign.
5. Do not mark Phase 7 accepted until the evidence is complete.
