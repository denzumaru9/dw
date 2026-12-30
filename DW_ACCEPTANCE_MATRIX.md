# DW — Matriks Acceptance, Integrasi, Merge, Release, Operational Readiness
**Status: Aturan disetujui; dokumentasi ini diterapkan melalui PR.**

## A. Risk-based test minimum
| Change | Minimum |
|---|---|
| Critical path | Automated test each relevant change; unit/contract/integration/security by risk |
| Noncritical | Staged tests by risk/change type; applicability recorded |
| API/contract | Contract/API + producer-consumer integration |
| Cross-module/lane | Integration + regression |
| Auth/authz/security | Specific approval, security review/test |
| DB/data | Migration, integrity, backup/recovery, relevant regression |
| Android | Build/unit/instrumented/device test as applicable |
| Infrastructure | Config/health/cost/resource separation/recovery checks |
| RC/stable release | Regression and acceptance |
| Integrated system | E2E/system acceptance |

Test cases, thresholds, environment, owner, and pass criteria must be defined per phase/module. Mock/stub is not proof of real integration. Evidence must avoid secrets/PII.

## B. Lane and phase workflow
Audit actual state → scope/approval → contracts/dependencies → lane implementation → lane tests → integration coordinator review → second specialist cross-check for critical work → staged integration → integration/regression tests → in-scope fix/retest → PR/evidence → acceptance → merge one at a time → verify main and next PR against latest main.

## C. PR/merge gates
Scope/dependencies clear; review/checks complete; relevant tests pass; no critical blocker; contracts/conflicts resolved; docs/evidence/SHA updated; merge authorized; only one PR merged at a time. Verify main after merge. Merge is not deploy permission.

## D. Release stages
Internal Release → Release Candidate → Stable Release. Each has version/changelog, audit/test evidence and SHA. RC needs regression/acceptance and no critical blocker; Stable requires all release gates. Rollback/downgrade requires approval; production deployment separately approved.

## E. Operationally Ready
DW may declare readiness only when evidence verifies:
- [ ] Roadmap phases accepted against criteria.
- [ ] Main components integrated and functioning.
- [ ] Required tests pass; no critical blocker.
- [ ] Security/auth/access verified.
- [ ] Backup and recovery tested.
- [ ] Monitoring/health checks work.
- [ ] Protected audit log traceable.
- [ ] Android Terminal stable with DW.
- [ ] Independence from ChatGPT session and Codespaces proven.
- [ ] Docs/runbooks match actual system.
- [ ] Evidence, test results and SHAs retrievable.
- [ ] Rp0 confirmed; no hidden cost commitment.
- [ ] DW resources separated from ENCEP.
- [ ] Capability statuses and limitations are honest.

Readiness does not authorize deployment, security response, destructive action, or unrelated changes.

## F. Evidence examples
Commit/PR SHA, test logs/toolchain, build/device artifact, health check, backup/recovery proof, redacted config, approval/audit record, versioned runbook. Never include token/password/private data.

## G. Capability status
Implemented = available and verified working. Partially Implemented = only partly available. Planned / Blocked = not available or dependency-blocked. Code/mock/stub/design/docs alone do not prove implemented. Each claim cites evidence appropriate to risk.

## H. GitHub/Codespaces runtime proof — mandatory before Android acceptance
- [ ] Exact commit SHA, branch, environment, and runtime launch procedure recorded.
- [ ] DW process/service is observed running; health/readiness reflects real checks and unknowns.
- [ ] A real request is accepted, processed, and answered; correlation IDs and persisted result are verified.
- [ ] DW reads the canonical roadmap and resolves the permitted objective/phase and dependencies correctly.
- [ ] Task lifecycle is exercised through completion or an evidence-backed blocked/needs-owner result.
- [ ] Model/provider identity is recorded and a real inference (not mock/canned/fixture) produces output.
- [ ] Output quality is evaluated against a fixed task set for instruction-following, reasoning, coding correctness, consistency, and error handling; latency/resource limits are recorded.
- [ ] Memory Service and engineering pipeline contracts/integrations are verified with relevant tests.
- [ ] Runner/workflow state is reconciled with owner instruction without dispatching or enabling an unapproved workflow.

CI success, a configured endpoint, a model load event, a source file, or an enabled workflow does not satisfy these items by itself.

## I. Android/device acceptance is final-only
Android build/unit CI may be used as implementation checks where relevant, but no owner-device, GGUF import, APK install, offline/reconnect, notification, or end-to-end device acceptance is performed during the GitHub-first stage. Run one consolidated device acceptance campaign only after the required roadmap foundations are complete and the owner authorizes it. Do not request interim APK installation.


## J. Phase 0 owner acceptance record — 2026-12-30

**Status: ACCEPTED / COMPLETE.** The repository owner explicitly declared Phase 0 complete after confirming all 19 manual checklist items as passed. The checklist is versioned at [Phase 0 Manual Acceptance](docs/PHASE_0_MANUAL_ACCEPTANCE_2026-12-30.md), and the structured record is in `roadmap_evidence.json`.

- Login and connectivity: 4/4 passed.
- Message communication: 5/5 passed.
- Session and recovery: 4/4 passed.
- Sidebar and presentation: 6/6 passed.
- Total: **19/19 passed**.

This is an owner-confirmed manual acceptance record, not a claim that tests were re-run during the documentation commit. It does not assert final APK acceptance or physical Vivo Y16 acceptance. Phase 7 device acceptance remains a separate final-only gate.
