> **Historical audit snapshot — not current repository status.** This audit describes `main` at commit `f71368c9bc1a4763d350a4e2f9c9110703b82119` on 2026-12-28. Later commits added Android Kotlin Core source, and the roadmap was reorganized on 2026-12-31: Android is now Phase 13 and Phase 7 is Python engine integration. Use `docs/DW_ENGINE_ROADMAP_MAP.md` and `docs/PHONE_FIRST_ARCHITECTURE.md` for the current source map and target. Do not treat the findings below as current source inventory.

# DW repository audit — 2026-12-28

## Scope and method

Read-only audit of public repository `denzumaru9/dw` at `main` commit
`f71368c9bc1a4763d350a4e2f9c9110703b82119`. Inspected repository metadata,
recursive source tree, Android Gradle/manifest/Kotlin source, roadmap and
execution/evidence JSON, project rules, architecture/release/runtime docs,
recent workflow runs, branch protection/rulesets, open PRs, and releases.
No production service, secret, owner data, D1 data, or deployment was accessed.

## Repository facts

- Default branch: `main`; repository is public.
- Audited tree: 442 entries.
- Open pull requests: **0**. There was no active PR to merge at audit time.
- Published GitHub Releases: **0**.
- Main branch protection: disabled; rulesets endpoint returned an empty list.
- Latest main commit: `f71368c9bc1a4763d350a4e2f9c9110703b82119`.
- Latest main workflow runs for Full Phase Diagnostics, Memory Service, and
  the main push validation completed successfully.
- No Android release signing configuration or owner-controlled signing
  identity is present in the repository.

## Findings

### P0 — Phone-first target is not implemented in the current Android source

The Android app on audited main is a native Kotlin/Compose Terminal gateway
client. It contains:
- `MainActivity.kt`: login, gateway conversation UI, device report, logout.
- `TerminalApi.kt`: authenticated HTTPS/WebSocket gateway API.
- `TokenVault.kt`: Android Keystore-backed owner token storage.
- `TerminalOutbox.kt`: encrypted offline message queue.
- `OutboxFlushWorker.kt` and `TerminalInboxSyncWorker.kt`: WorkManager
  network delivery and inbox synchronization.
- `DeviceCapabilities.kt`: read-only device capability reporting.
- API, capability, and storage unit/instrumentation tests.

The audited main tree does **not** contain:
- A Kotlin DW Core composition root or Unified Brain host.
- A Kotlin planner, policy/capability registry, executor, validator, task
  ledger, or recovery coordinator.
- Room-backed DW Core memory/task storage.
- JNI/C++ llama.cpp source, CMake/NDK configuration, GGUF loader, or local
  inference UI.
- A local Core request → inference → response path.

The offline outbox queues messages for later network delivery. It is not
offline AI and does not prove an offline DW Core.

### P0 — Android inference documentation contradicts main source

`docs/android-llama-cpp-integration.md`,
`docs/LOCAL_RUNTIME_ACCEPTANCE.md`, and historical Fase 1 text claim an
Android JNI llama.cpp implementation, GGUF import/load UI, and local chat.
Those implementation files and build configuration are absent from the
audited main tree. The source tree is authoritative for current capability.
Historical PR/run references are not proof that the implementation exists
in the current main snapshot. Documentation must be corrected and the missing
runtime must be reimplemented and tested before any local-inference claim.

### P1 — Android product update path is absent on main

- No GitHub Release exists.
- Current Android build produces debug artifacts; production release signing
  is not configured.
- A debug package uses an application ID suffix and cannot be updated into
  the production application ID.
- A same-certificate signed release chain is required for Android in-place
  updates.
- The Phone-First branch introduces an explicit in-app release checker,
  bounded APK download, SHA-256 verification, and system-installer handoff.
  End-to-end update acceptance remains blocked until a stable owner-controlled
  signing identity and first signed release are available.

### P1 — Repository governance

The `main` branch is not protected and there are no rulesets/required checks.
This is a governance weakness, not authorization to change repository
protection. A separate owner decision is required before changing it.

### P1 — Reproducibility and supply chain

Python `requirements.txt` currently declares only `cryptography>=42.0.0`;
the base dependency set is not fully locked. Android Gradle dependency
versions are declared directly, but there is no Gradle dependency verification
metadata in the audited tree. GitHub Actions references are SHA-pinned in the
existing workflow hardening work; this does not lock all Python/Gradle
transitive dependencies. Lockfile changes must be scoped and reviewed as
their own supply-chain work; no critical dependency policy is changed here.

### P1 — Desktop is not an available host

Python Core modules and CLI/runtime composition exist for desktop/Codespaces,
but no packaged, installable desktop product is part of the current Android
source. This is not a blocker for the phone-first direction because the owner
does not currently have a computer.

### P2 — Memory, encryption, and recovery

Python source includes task ledger, hash-chained engineering memory,
knowledge consent/scope, AES-256-GCM encryption, HKDF key separation,
owner-local MEK handling, and encrypted backup/restore APIs. These are
meaningful Python-side foundations. They are not a Kotlin/Android Core
implementation. Restore acceptance previously used dummy data in the isolated
`tesdw` repository; do not extrapolate this to a restore test of owner data,
D1, or production. Cloudflare D1 retention is not an independent backup.
An independent R2 backup/restore path has not been demonstrated.

### P2 — Multimodal

Python-side PDF text extraction, image/OCR, local STT/TTS, local VLM endpoint,
and bounded video-frame sampling exist with documented limits. These are not
integrated into the audited Android host and are not proof of multimodal
acceptance on Vivo Y16.

### P2 — Device acceptance

No physical Vivo Y16 end-to-end acceptance is recorded for local Brain,
local inference, memory/task recovery, or in-app update. Emulator compilation
and GitHub CI are not device acceptance.

## Roadmap truth at audit time

- `roadmap_execution.json`: schema 2, active phase 8, implementation queue
  1–9, implementation-completed phases 1–7.
- `accepted_phases=[]`.
- All Phase 0–9 entries remain `IN_PROGRESS`.
- `roadmap_evidence.json` contains no phase acceptance entries.
- Phase 10 is separately recorded as functionally complete on 2026-12-27.
- Phase 10 does not make the Android app a local Core host and does not change
  Phases 0–9 acceptance state.

Do not modify active phase, queue authorization, accepted phases, or evidence
state as part of this architecture/documentation correction.

## Priority order for the Phone-First target

1. Correct source/documentation mismatch and keep current phase state truthful.
2. Define language-neutral contracts and Python-to-Kotlin module mapping.
3. Build the Android Core host and deterministic offline lifecycle.
4. Integrate a bounded local inference runtime only after source/build integration.
5. Port memory, task ledger, checkpoint, recovery, policy, validation, and
   evidence semantics to Android storage and lifecycle.
6. Add final device acceptance on the actual Vivo Y16.
7. Complete signed release and in-app updater acceptance after the owner-controlled
   signing identity and first signed release are available.
8. Keep Cloudflare and Phase 10 optional; desktop is a future host upgrade.

## Protected boundaries preserved

This audit did not change branch protection, rulesets, secrets, credentials,
auth/authz, cryptography, CI privileges, Runner workflow/dispatch behavior,
Cloudflare Worker/D1/R2, deployment, production, paid infrastructure, or
owner data. Terminal Runner remains on the already-selected event-driven
mailbox behavior; no new schedule or polling path was added.
