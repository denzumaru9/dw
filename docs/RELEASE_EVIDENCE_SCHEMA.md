# Release Evidence Schema

Every phase evidence record is bound to the exact 40-character commit SHA and contains:
- Phase number (0–9)
- Artifact SHA-256 digest
- Before and after evidence SHA-256 digests
- Validation run reference and pass/fail result
- Independent review reference
- Risk review reference
- Cost review reference
- Owner approval reference (stored only as SHA-256)

The append-only journal stores metadata and digests, not artifact bodies or raw approval references. Evidence references must resolve to independently reviewable source material. The evaluator checks completeness only; it does not authenticate external reviewers or independently verify referenced artifacts.

## Fixed scorecard weights

| Phase | Weight |
|---|---:|
| 0 | 10 |
| 1 | 15 |
| 2 | 10 |
| 3 | 12 |
| 4 | 10 |
| 5 | 10 |
| 6 | 8 |
| 7 | 10 |
| 8 | 10 |
| 9 | 5 |
| **Total** | **100** |

No score is produced from feature counts or implementation status. NOT RUN, BLOCKED, IN PROGRESS, missing, or non-independent evidence cannot receive full points. Any hard-gate violation voids a 100/100 claim.
