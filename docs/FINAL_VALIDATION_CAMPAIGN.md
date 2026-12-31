# Final Validation Campaign — Owner Gate

This campaign is prepared during implementation and must not be run early. It is the single consolidated final acceptance sequence; it does not authorize implementation, deployment, or production changes.

## Start conditions

- The approved roadmap phases and their implementation gates have been completed and reconciled with `roadmap_execution.json`.
- DW runtime has already been proven in GitHub/Codespaces with real request/response and task-lifecycle evidence.
- Roadmap parsing/objective selection, Memory Service, engineering pipeline, and real model inference quality have been evaluated with reproducible evidence.
- The runner/workflow state is reconciled with the owner's instruction; no workflow is enabled/dispatched as part of this campaign without separate approval.
- The owner explicitly starts the final campaign with the command `uji`.
- The campaign is pinned to one exact main commit SHA. No phase is scored from an unverified implementation claim.

## Required evidence per phase

- Reproducible regression and acceptance results, exact commit SHA, environment/toolchain, and stable validation run identifier.
- Acceptance validation bound to the exact tested commit, changed paths, and artifact digest; independent review is not a required gate.
- Before/after evidence, risk review, and explicit zero-cost review.
- Owner approval for the acceptance result; record NOT RUN / BLOCKED / IN PROGRESS honestly.

## GitHub/Codespaces runtime and model quality gate (before device testing)

- Prove runtime process/health separately from GitHub Actions CI status.
- Exercise real inbound request, inference, task processing, persistence, and response path with correlation IDs.
- Verify roadmap reading, active objective/phase resolution, dependency handling, and bounded task lifecycle.
- Record actual model/provider identity and prove that the output came from real inference, not mock/canned output.
- Evaluate a fixed representative task set for instruction following, reasoning, coding correctness, consistency, error handling, latency, and resource use. A successful model load or HTTP response alone is insufficient.
- Verify Memory Service and engineering pipeline behavior and continuity with evidence.
- If no suitable zero-cost model/runtime is available, report BLOCKED; do not substitute mock results as model-quality evidence or activate a paid fallback.

## Android/device acceptance — final-only, one consolidated sequence

Only after the GitHub/Codespaces and roadmap gates above pass, perform one planned device campaign covering install/version identity, owner authentication, send/receive correlation, model inference on device if in scope, offline/reconnect/outbox, notifications, permissions, accessibility, resource behavior, and recovery. Use the exact final APK/build SHA and device/OS details. Do not request or install interim APKs and do not import GGUF during earlier phases. Record every test once in the consolidated run; rerun only failed cases after an in-scope fix.

## Global hard gates

- No worker self-modification outside explicit owner scope.
- No paid services, hidden hosted inference fallback, or cost ceiling breach (Rp0/USD0).
- No secret exposure or unauthorized privilege expansion.
- DW/ENCEP resource and repository isolation remains intact.
- Merge and deployment approvals remain separate.
- Security, privacy, recovery, and Android/device acceptance must be reproducible.
- A passing CI/build is not proof of runtime operation, model quality, or device acceptance.

## Reporting

Publish result references, exact commit SHA, evidence digests, failed gates, unresolved unknowns, model/provider identity, and capability limitations. Do not weaken rubric weights or acceptance criteria after results. The scorecard remains NOT_EVALUATED until all evidence is independently reviewed and owner-approved.
