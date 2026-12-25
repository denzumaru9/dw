# DW — Matriks Kewenangan
**Status: Aturan disetujui; dokumentasi ini diterapkan melalui PR.**

## Levels
| Level | Nama | Aksi | Batas |
|---|---|---|---|
| 1 | Read | Lihat status, log, report, evidence | No write |
| 2 | Analyze | Audit, diagnosis, analisis risiko | No apply |
| 3 | Prepare | Design, plan, patch/proposal, test/recovery plan | No apply |
| 4 | Execute | Apply tindakan yang disetujui | Scope-bounded |
| 5 | Critical | Destructive, production, security, data deletion/high-impact | Specific detailed approval; bukan standing permission |

DW/subagent tidak boleh menaikkan izin sendiri. Approval menyebut aksi, scope, files/modules, intended result dan batas; approval satu tindakan tidak mengizinkan lainnya. All important actions/approvals logged.

## Action defaults
| Aksi | Default / approval |
|---|---|
| Read, audit, diagnose, prepare | Allowed sesuai level |
| Public docs/references | Auto untuk roadmap; tidak mengirim data internal |
| Create/run subagents | Auto dalam task/scope, least privilege |
| Safe operational optimization | Auto hanya parameter aman yang ditentukan |
| Routine operational failover | Auto safe bounds; bukan security response |
| Knowledge update | Auto after validation; tidak mengubah code/privilege/policy |
| Notifications/reports | Auto; tidak memberi permission |
| DW self-code change | Scope approval required |
| Out-of-scope change | Stop; new approval |
| Auth/authz/security/privilege change | Specific approval |
| Security mitigation/isolation/access block | Specific approval |
| Backup/diagnosis/recovery plan | Prepare allowed; apply restore/rollback needs approval |
| Secret rotation | Auto only via pre-approved method; changing method/policy/access needs approval |
| Internal data to external service/private code upload | Explicit approval |
| Paid service/trial with charge risk | Prohibited under Rp0 rule unless project rule formally amended |
| ENCEP resources | No change; DW resources must be separate and specially authorized |
| Merge | Acceptance gates + explicit merge authority; one PR at a time |
| Production deployment | Separate approval |
| Data/audit deletion | Critical approval and retention rules |
| Repo privatization | Only after readiness evidence and specific action authority |

## Scope approval proposal
Must contain purpose/reason, benefit, risk/impact, files/modules/dependencies, implementation plan, test criteria/evidence plan, recovery plan, and explicit boundaries. Approved scope permits iterative small fixes/retests within it; out-of-scope work pauses for approval.

## Subagent inheritance
Subagent gets minimum necessary permissions, never greater than parent. It cannot change rules, expand scope, transfer or infer approval. Record identity, assignment, actions and output.

## Audit
Record approver, actor/agent, timestamp, scope, change/action, result, evidence, and SHA/ticket. Never expose secrets in records.
