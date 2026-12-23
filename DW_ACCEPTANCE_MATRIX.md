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
