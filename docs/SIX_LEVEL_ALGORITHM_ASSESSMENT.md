# DW Six-Level Algorithm Capability Assessment

This assessment restores the six-tier structure without treating deterministic fixtures as proof of model intelligence.

| Level | Tier | Challenge | Execution |
|---|---|---|---|
| 1 | Basic | Run-length encoding and binary search | Registered Runtime task in disposable Git repository |
| 2 | Intermediate | Dijkstra shortest path | Registered Runtime task in disposable Git repository |
| 3 | Advanced | Deterministic topological ordering | Registered Runtime task in disposable Git repository |
| 4 | Expert | Minimum-cost flow | Registered Runtime task in disposable Git repository |
| 5 | High | Natural-language design and implementation of minimum-cost maximum-flow | Real local-model test; opt-in |
| 6 | Elite | Natural-language design and implementation of multi-objective constrained path search with Pareto frontiers | Real local-model test; opt-in |

## Safety and evidence boundaries

- All coding exercises use disposable temporary Git repositories. They do not target DW source, identity, security policy, workflows, memory, credentials, or production data.
- Levels 1–4 and the existing Elite Runtime fixture are deterministic Runtime-path checks. They verify task application and acceptance behavior, not model reasoning quality.
- Levels 5–6 invoke the actual DW model-driven generator. Both require an explicitly configured local loopback model; cloud providers are not enabled by this assessment.
- Model-driven levels are skipped unless explicitly opted in. No model download, provider fallback, hosted paid inference, or network endpoint outside the configured local provider is introduced.
- A skipped model level is NOT_RUN, never PASS. Hosted CI can validate the harness and deterministic tiers but cannot claim model-quality acceptance without a real local inference run.
- Each model-driven level protects its acceptance tests by SHA-256 and asserts that DW changed only the designated implementation file.
- Level 5 retains its bounded repair flow. Level 6 fails with the actual protected-suite evidence rather than silently accepting an incomplete solution.

## Run

Run the deterministic Runtime assessment suite:

```bash
python -m unittest discover -s tests -p 'test_four_level_algorithm_coding.py' -v
python -m unittest discover -s tests -p 'test_elite_level_algorithm_coding.py' -v
python -m unittest discover -s tests -p 'test_dw_six_level_algorithm.py' -v
```

For actual model-driven High and Elite assessment, configure a local Ollama loopback endpoint and the local-only provider settings required by DW, then run:

```bash
DW_RUN_HIGH_LEVEL_ALGORITHM_TEST=1 python tests/test_dw_high_level_algorithm.py
DW_RUN_SIX_LEVEL_ALGORITHM_TEST=1 python tests/test_dw_six_level_algorithm.py
```

The Level 5 and Level 6 runs are intentionally explicit. They must not be enabled in hosted CI unless a verified local inference service is deliberately provided. Results must record model identity, actual outputs, test outcomes, latency, resource use, and any skips or limitations.

A pass applies only to these defined algorithm challenges. It is not proof of unrestricted algorithmic competence or general intelligence.
