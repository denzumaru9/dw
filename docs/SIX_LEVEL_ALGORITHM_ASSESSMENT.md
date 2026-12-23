# DW Six-Tier Model-Driven Algorithm Capability Assessment

The restored assessment is the original six-tier, local-model-only test harness at `tests/test_dw_algorithm_levels.py`. Each tier gets its own disposable Git repository, a protected acceptance fixture, and a hard 120-second generation limit.

| Tier | Challenge | Core capability |
|---|---|---|
| Very Low | Count even integers | Basic iteration, empty inputs, generators |
| Low | Stable merge sort | Sorting, stability, key functions, input preservation |
| Mid | Dijkstra shortest paths | Graph traversal, distance relaxation, validation |
| Upper | Weighted interval scheduling | Dynamic programming and compatibility boundaries |
| High | Minimum-cost maximum-flow | Residual networks, reverse edges, negative edge costs |
| Very High | 8-puzzle shortest solution | A* / informed optimal search, admissibility, solvability |

## Execution and evidence

- Every level uses a separate temporary Git repository and only permits edits to `src/solution.py`.
- Each generated implementation is executed against protected deterministic acceptance cases.
- If acceptance fails, the harness feeds the real failure output back for one bounded repair attempt. It does not retry indefinitely.
- Every generation attempt is limited to 120 seconds.
- The assessment is opt-in through `DW_RUN_SIX_TIER_ALGORITHM_TEST=1`; ordinary unit-test discovery skips it.
- A skipped assessment is NOT_RUN, never PASS.
- The model is local Ollama only. External AI/cloud fallback is disabled. Hosted CI provisions a temporary local Ollama process and a pinned model for the PR validation job; it does not use a paid inference API.
- This measures performance on these six defined algorithm tasks. It is not proof of unrestricted general intelligence.

## Run locally

Configure a loopback Ollama endpoint and local-only provider settings, then run:

```bash
DW_EXTERNAL_AI_ENABLED=false \
DW_PROVIDER_ORDER=local \
DW_LOCAL_MODEL_URL=http://127.0.0.1:11434/v1/chat/completions \
DW_LOCAL_MODEL=qwen2.5-coder:3b \
DW_LOCAL_TIMEOUT_SECONDS=120 \
DW_MAX_OUTPUT_TOKENS=4000 \
DW_CAPABILITY_ASSESSMENT=1 \
DW_LOCAL_CONTEXT_CHARS=6000 \
DW_LOCAL_MEMORY_CHARS=1000 \
DW_RUN_SIX_TIER_ALGORITHM_TEST=1 \
python tests/test_dw_algorithm_levels.py
```

## CI boundary

The PR validation job provisions Ollama only inside the ephemeral GitHub-hosted runner, binds it to loopback, disables cloud mode, pulls the configured local model, and runs this opt-in suite. The separate DW Terminal Runner/autonomous job is not dispatched or enabled by this assessment. No model files, credentials, memory databases, or generated artifacts are committed.
