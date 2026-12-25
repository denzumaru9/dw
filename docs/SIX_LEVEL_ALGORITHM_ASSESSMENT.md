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

- Every level gets a separate temporary Git repository and only permits edits to `src/solution.py`.
- Each generated implementation is executed against protected deterministic acceptance cases.
- If acceptance fails, the harness feeds the real failure output back for one bounded repair attempt. It does not retry indefinitely.
- Each generation attempt is limited to 120 seconds.
- The assessment is opt-in through `DW_RUN_SIX_TIER_ALGORITHM_TEST=1`; ordinary unit-test discovery skips it.
- A skipped assessment is NOT_RUN, never PASS.
- The model backend is local Ollama only. The provider rejects non-loopback endpoints and has no cloud fallback.
- Hosted CI validates that the assessment harness imports and remains opt-in. It does not install Ollama, download a model, or claim model-quality acceptance. The actual six-tier model run must occur in an explicitly configured local environment.
- A pass measures performance on these six defined algorithm tasks. It is not proof of unrestricted general intelligence.

## Run locally

Start a local Ollama instance with the chosen model already available, then run:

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

The pull-request validation workflow runs the ordinary test suite and separately verifies the six-tier harness in its default skipped/opt-in state. It does not provision Ollama, download model weights, or call a paid/cloud inference service. The separate DW Terminal Runner/autonomous workflow is not dispatched or enabled by this assessment. No model files, credentials, memory databases, or generated artifacts are committed.
