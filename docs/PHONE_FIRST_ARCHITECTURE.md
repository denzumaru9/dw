# DW Phone-First Architecture

**Status:** target architecture; implementation and device acceptance are still in progress.  
**Decision date:** 2026-12-28  
**Primary device:** Vivo Y16, Android 12 / API 31.

## 1. Product decision

The owner currently has an Android phone only and no desktop/laptop. DW must therefore be designed phone-first. The Android device is the initial and only owner-operated host; a computer is a future capacity upgrade, not a prerequisite for DW to exist.

GitHub remains the source repository, CI, version history, and release distribution channel. Cloudflare remains an optional relay/synchronization service. Neither is the permanent DW Core host. Phase 10 remains the optional ChatGPT ↔ DW communication bridge; it is not a new phase and is not a runtime dependency.

## 2. Runtime topology

```text
Owner
  │
  ▼
DW Android Application (native Kotlin)
  ├── DW Core Host / lifecycle service
  │    ├── Brain coordinator and policy gates
  │    ├── planner and task graph
  │    ├── bounded capability executor
  │    ├── validator and evidence verifier
  │    ├── task ledger / checkpoint / recovery
  │    └── memory and knowledge interfaces
  ├── Model Manager
  │    ├── local LLM adapter (when integrated and device-accepted)
  │    ├── optional compact vision / OCR adapter
  │    └── optional STT / TTS adapters
  ├── Android platform adapters
  │    ├── Room / SQLite persistence
  │    ├── Android Keystore
  │    ├── app-private model and backup storage
  │    ├── foreground service for visible long-running work
  │    └── WorkManager for deferred/recoverable work
  └── optional network adapters
       ├── Cloudflare relay / memory sync
       └── Phase 10 ChatGPT bridge
```

The Android application must become a real Core host, not only a gateway client. The current `main` source is still primarily a Terminal gateway client. This architecture is a target, not a claim that all boxes already exist.

## 3. Offline and online behavior

### Offline
- Core policy, task state, deterministic planning/execution, local memory, validation, and recovery must work without a network connection.
- Local inference is available only after a model runtime and compatible model have been integrated and accepted on the actual device.
- Unsupported tasks must return an explicit offline/unsupported state; never fabricate an answer or silently route to a paid/cloud model.
- Network-bound tasks remain queued and visibly pending.

### Online
- Synchronize only owner-authorized records through explicit authenticated contracts.
- Cloudflare and Phase 10 are optional adapters; failure or unavailability must not stop local Core tasks.
- No external AI fallback and no paid services; cost target remains Rp0/USD0.

### Future computer
A later desktop host may run the same Core contracts with stronger models and resources. The phone can become a companion/client and retain its local functions. Memory and task data require versioned, authenticated, conflict-safe synchronization; do not share a live SQLite file between devices.

## 4. Vivo Y16 resource profile

The last owner-provided device report recorded Android 12/API 31, 8 CPU cores, approximately 3.72 GB total RAM, a 256 MB application heap class, approximately 1.21 GB available RAM, and approximately 2.05 GB free app storage. These values are snapshots, not fixed guarantees.

Design requirements:
- CPU-first; no assumption of a usable GPU/NPU inference delegate.
- Bound model size, context length, token output, thread count, temporary files, and concurrent jobs.
- Keep native model allocations in the process memory budget; Java heap limits do not cap native allocations.
- Do not load a model automatically or bundle large model weights into the APK.
- Use explicit owner-selected model import, integrity verification, and preflight; refuse safely when memory/storage headroom is insufficient.
- One inference context at a time until concurrency is proven safe.
- Long-running work must be visible and cancellable. Android may stop background processes; DW must persist state before yielding and recover from the ledger.

## 5. Python-to-Kotlin strategy

Python remains the reference implementation, engineering environment, and contract/test source. Do not try to run the entire Python package inside Android as the production Core.

Reuse:
- JSON schemas, state names, event formats, policy tables, limits, test vectors, and protocol contracts.
- Algorithms that are language-neutral and can be ported without semantic changes.
- Existing Python tests as behavioral specifications; add shared golden fixtures for cross-language parity.

Adapt or port:
- Runtime composition, Brain coordinator, planner, task lifecycle, policy gate, validator, task ledger, memory journal, and recovery to Kotlin/Android services.
- SQLite persistence to Room/SQLite with explicit schema migrations and Android lifecycle handling.
- cryptographic behavior to Android Keystore-backed keys and vetted platform crypto APIs; never copy Python key-file assumptions into Android.
- inference to a native Android runtime adapter with bounded memory and cancellation.
- file/process/network operations to Android scoped storage, WorkManager/foreground service, and explicit permission contracts.

Do not reuse directly:
- Python subprocess/shell execution, POSIX file permissions, Python event loops, server-only HTTP listeners, desktop paths, and Python package runtime.
- A Python module's presence or a passing Python test does not prove its Kotlin counterpart works.

## 6. Current source audit boundary (2026-12-28)

The checked `main` tree contains the native Kotlin Terminal app, gateway API, encrypted token vault, encrypted offline outbox, WorkManager synchronization, device capability reporting, and Android tests. It does **not** contain JNI/C++ llama.cpp source, CMake configuration, an Android local inference engine, a Kotlin Unified Brain host, or Room-backed DW Core/task ledger integration. The existing `docs/android-llama-cpp-integration.md` and the Android section in `docs/LOCAL_RUNTIME_ACCEPTANCE.md` had described an earlier implementation that is not present in this `main` snapshot; source takes precedence and those claims must not be used as current acceptance evidence.

## 7. Android update behavior

The app includes an owner-triggered **Periksa pembaruan** control. It checks only published GitHub Releases for the official repository, reads the `dw-update.json` release manifest, downloads the named APK inside the app, verifies the SHA-256 digest and bounded size, then opens Android's package installer.

Requirements:
- No workflow artifact page or manual artifact download is required.
- The release must be a signed APK with the same application ID and signing certificate as the installed release.
- `versionCode` must increase monotonically.
- The manifest and APK must be published together in the same GitHub Release.
- The app never installs silently. Android requires the user to authorize installs from this app when needed and confirm the package update in the system installer.
- Debug builds cannot update into the production package. The current repository has no published Android release and no owner-controlled release signing key, so the updater's end-to-end release path remains blocked until signing and a first signed release are authorized.

Manifest example:

```json
{
  "schema": 1,
  "applicationId": "id.dw.terminal",
  "versionCode": 2,
  "versionName": "0.2.0",
  "minSdk": 26,
  "apkAsset": "DW-Terminal-0.2.0.apk",
  "sha256": "<64 lowercase hex characters>",
  "releaseNotes": "Ringkasan perubahan versi."
}
```

## 8. Acceptance gates

1. **Core host:** app starts offline; Core composition root and lifecycle are real, not a UI stub.
2. **Deterministic path:** Owner request → policy → plan → task ledger → executor → validator → evidence → response works without network.
3. **Persistence/recovery:** close/kill/restart app; recover only safe eligible tasks without duplicate side effects.
4. **Inference:** actual local model response on Vivo Y16, including memory pressure, cancellation, multi-turn behavior, and offline operation.
5. **Security:** owner authentication, capability allowlist, consent, Android Keystore, backup/restore, data isolation, and no arbitrary shell.
6. **Network adapters:** optional relay/Phase 10 works without becoming a Core dependency.
7. **Updater:** release manifest validation, URL allowlist, APK hash, same-signature upgrade, version rollback rejection, and system installer confirmation.
8. **Device campaign:** final integrated acceptance on the owner's physical Vivo Y16. Emulator/build/unit tests are necessary but not substitutes.

No phase is accepted merely because this architecture or documentation exists. Keep all phase states and `accepted_phases` unchanged until their own evidence-backed gates pass.

## 2026-12-29 integration update

The active Phase 7 PR branch now includes a bounded Brain global control cycle and a restricted algorithm sandbox. The cycle observes Core diagnostics, reconciles journal state, selects a dependency-ready objective only under current Core policy, records a decision, and explicitly does not launch task execution. The sandbox is a separate Android isolated UID service reached through bounded IPC; it uses Rhino ES6 safe standard objects, denies Java class access, limits candidate source/test cases/instructions/output, and returns PASS/FAIL/BLOCKED against supplied reference cases only. It is not an unrestricted shell or compiler.

Core technical knowledge schema v11 stores Owner consent, scope, retention, source provenance/version, confidence, digest, category/tags and encrypted metadata; retrieval authenticates metadata/content, checks expiry and ranks bounded results. Qwen remains disabled in Android Core. This is implemented source awaiting Kotlin/Gradle CI, API 31 instrumentation, emulator and Vivo Y16 acceptance; it is not a release claim.
