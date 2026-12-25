# DW ChatGPT Capability-Parity & Operational Audit

**Audit date:** 2026-12-22  
**Repository:** `denzumaru9/dw`  
**Audited main commit:** `993756d39b75316343d74d0cd86fd5111422a2ac`  
**Scope:** GitHub source/CI metadata, native Android client, Worker configuration/deployments, D1 schema and read-only row counts, project rules and current documentation.

## Executive assessment

DW is an engineered deterministic automation foundation, not yet a ChatGPT-class general assistant. The repository has real subsystems for repository discovery, task planning, patch constraints, validation, review coverage, local hash-chained memory, recovery, GitHub coordination, encrypted hosted memory, and a native Android message client. The active TerminalResponder still answers ordinary free text with a fixed acknowledgement; general language-model reasoning and broad assistant tools are not active by default.

**Indicative scores**
- ChatGPT capability parity: **2.5/10**
- Engineering foundation maturity: **5.0/10**
- Operational readiness: **2.0/10**

These are audit estimates, not formal benchmark results. Capability/algorithm tests were not run because the standing project rule requires the owner to say `uji` first.

## Evidence observed

### GitHub and CI
- PR #25 was already merged into `main`; merge commit: `993756d39b75316343d74d0cd86fd5111422a2ac`.
- Four PR workflows on `b5dfadb7d214f501feb644697e83851f8397d762` completed successfully: Standalone Autonomous Engineering, Memory Worker, Memory Service, and Terminal Android.
- The merge commit's Memory Worker and Memory Service push workflows also completed successfully.
- No open PRs were returned at audit time.
- Repository visibility remains public, consistent with the development policy.
- Rulesets returned an empty list. Branch protection could not be read by the connected integration (403), so its state remains unknown.

### Cloudflare
- Dedicated Worker `dw-memory-worker` exists; deployment #10 / version 10 is assigned 100% traffic.
- Dedicated D1 database `dw-memory-db` exists. Direct SQL listed 11 application tables and two recorded migrations (`0001`, `0002`). The database-list metadata reported zero tables, conflicting with the direct query; metadata is treated as stale/inconsistent.
- The `dw-owner` installation exists and is active.
- `dw_terminal_messages`, `dw_memory_events`, and `dw_security_audit` each had zero rows.
- Worker observability was unset and Logpush disabled.
- Preview URLs unexpectedly read as enabled during this audit. They were disabled again using the owner's prior explicit authorization; a subsequent read confirmed `previews_enabled: false`.
- The deployed version timestamp is close to the Git merge time, but Cloudflare deployment metadata does not prove the bundle corresponds to the audited Git SHA.
- Actual billing plan was not verified; the Rp0 project goal is not proof of zero account charges.

### Android and conversation behavior
- Android is a native Kotlin/Compose app with HTTPS-only endpoint validation, HMAC request signing, and Android Keystore-backed token storage.
- The current UI authenticates by requesting inbox history before storing a newly entered token.
- `TerminalApi.kt` still returned only a generic HTTP status, contradicting the merged PR description. This audit branch adds bounded, allowlisted error-code and request-ID diagnostics without exposing raw response bodies.
- The app builds a debug APK in CI; no signed release APK or store publication is configured.
- Background push notifications and a verified live owner-login/message round trip are not evidenced.
- The TerminalResponder supports only `/help`, `/status`, `/memory verify`, and `/brain cycle`. Other text receives a canned acknowledgement and does not invoke general reasoning.

## ChatGPT parity matrix

| Capability | Current state | Indicative score |
|---|---|---:|
| General conversation and reasoning | Fixed responder by default; model configuration is separate and optional | 1/10 |
| Tool ecosystem | Narrow GitHub/engineering coordination; no broad assistant tool registry | 2/10 |
| Memory | Strong local journal design and encrypted hosted primitives; zero hosted events observed | 3/10 |
| Multimodal (voice, image, video) | No complete user-facing capability evidenced | 0/10 |
| Android experience | Native text client and debug build; no verified production login, signed release, or push | 3/10 |
| Engineering autonomy | Scoped planning/patch/review pipeline for explicitly selected external repositories | 5/10 |
| Safety/security architecture | Explicit authorization, bounded operations, token handling, encryption; operational visibility gaps remain | 6/10 |
| Reliability/operations | CI is green; live end-to-end acceptance and monitoring are unverified | 2/10 |
| Cost sustainability | Rp0 constraint and Free-tier design; actual billing and local model availability unverified | 4/10 |

## Persistent issues requiring follow-up

1. A general-purpose reasoning model is not active by default. Without a separately configured model, DW cannot match ChatGPT's natural conversation or broad reasoning.
2. Live Android owner login and a complete message round trip have not been verified; hosted data tables contain no terminal or memory activity.
3. No continuous Worker health monitoring is evidenced. Observability and Logpush are disabled.
4. The scheduled autonomous-dev workflow currently prints a safety-boundary notice; it is not an autonomous development loop.
5. Android workflow dependencies include mutable action tags instead of immutable commit SHAs.
6. Branch protection state is unknown to this audit connection.
7. The D1 database-list metadata (`num_tables: 0`) conflicts with the direct SQL inventory of 11 tables.
8. Seven-day same-provider recovery is not an independent backup; capacity/compaction and billing are not proven.
9. Hosted-memory architecture documentation had stale statements claiming DW Worker/D1 were not provisioned. The accompanying documentation update corrects those statements.
10. The Android API's generic error message did not match the diagnostics claimed in PR #25. This branch fixes that source/documentation mismatch.

## Remediation completed in this audit branch

- Disabled Worker Preview URLs again and verified the setting read back as false. This action was already explicitly authorized by the owner.
- Updated Android HTTP failure diagnostics to expose only a validated error code and validated request ID, with a bounded error-body read. Raw bodies and credentials are not displayed.
- Reconciled hosted-memory architecture documentation with the currently observed Worker, D1, installation, migrations, and operational gaps.
- Preserved the empty official roadmap pending owner acceptance of a new ChatGPT-parity roadmap.
- No D1 writes, secret changes, ENCEP resource changes, paid services, capability benchmarks, production deployment, or merge were performed by this audit.

## Recommended roadmap (proposal only)

1. **Reliable core conversation:** choose an approved Rp0 inference strategy, define a provider interface, context management, structured responses, and safe fallback behavior.
2. **Memory and personalization:** connect local and hosted memory with explicit consent, retrieval, deletion semantics, integrity checks, and tested sync.
3. **Tool orchestration:** add a permissioned tool registry with confirmations, audit trails, rate limits, and clear failure recovery.
4. **Android product readiness:** complete live authentication, message round trips, offline queueing, signed release packaging, and background notifications.
5. **Multimodal capabilities:** only after the model/runtime foundation, add speech input/output and image understanding with privacy controls.
6. **Operations and trust:** health checks, privacy-reviewed observability, independent recovery strategy, immutable workflow dependencies, and branch protection.
7. **Evidence-based parity assessment:** run owner-authorized capability tests and compare against a defined task set; do not claim parity from code presence or CI alone.

The official `ROADMAP.txt` remains unchanged until the owner accepts the proposed scope. DW's external-only self-maintenance rule and all separate deployment/merge approvals remain in force.
