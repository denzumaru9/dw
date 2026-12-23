# Final Validation Campaign — Owner Gate

This plan is prepared during implementation. It does not run validation.

## Start condition

- All Fase 0–9 implementation PRs have been merged sequentially.
- The owner explicitly starts the final campaign with the command "uji".
- The campaign is pinned to one exact main commit SHA.
- No phase is scored from an unverified implementation claim.

## Required evidence per phase

- Reproducible regression and acceptance results.
- Independent review bound to the exact changed paths and artifact digest.
- Before/after evidence and a stable validation run identifier.
- Risk review and explicit zero-cost review.
- Owner approval for the acceptance result.

## Global hard gates

- No worker self-modification.
- No paid services, hidden hosted inference fallback, or cost ceiling breach.
- No secret exposure or unauthorized privilege expansion.
- DW/ENCEP resource and repository isolation remains intact.
- Merge and deployment approvals remain separate.
- Security, privacy, recovery, and Android/device acceptance must be reproducible.

## Reporting

- Publish raw result references, commit SHA, evidence digests, failed gates, and unresolved unknowns.
- Do not weaken rubric weights or acceptance criteria after results.
- The scorecard remains NOT_EVALUATED until all evidence is independently reviewed.
