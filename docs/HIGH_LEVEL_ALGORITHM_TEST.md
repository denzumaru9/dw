# DW High-Level Algorithm Design Test

This is an opt-in integration test of DW's **model-driven design and coding path**,
not the registered-task patch applicator.

It asks DW to design and implement minimum-cost maximum-flow from a natural-language
specification. The expected design uses a residual network with reverse edges and
a shortest-augmenting-path strategy that handles negative edge costs (typically
Bellman-Ford initialization plus Dijkstra with reduced-cost potentials).

The test creates a disposable Git repository containing only:
- a tracked, intentionally incomplete \`src/min_cost_flow.py\`;
- a protected acceptance suite with 10 behavioral/scalability cases.

DW must infer the implementation, modify only the implementation file, and pass
the protected tests. If the first generated version fails, the harness feeds the actual
failure output back into DW for up to two bounded autonomous repair rounds; the tests
remain protected and only the implementation file may change. The cases include global residual rerouting (which defeats
greedy one-shot path selection), negative costs, flow limits, partial flow,
unreachable sinks, invalid input, immutability, and 40 independent augmenting paths.

## Run

Configure a local Ollama endpoint only. Set `DW_LOCAL_MODEL_URL` to an
HTTP loopback endpoint, `DW_LOCAL_MODEL` to the installed local model,
`DW_PROVIDER_ORDER=local`, and `DW_EXTERNAL_AI_ENABLED=false`.
The provider layer rejects cloud providers while external AI is disabled.

Then run:

\`\`\`bash
DW_RUN_HIGH_LEVEL_ALGORITHM_TEST=1 python tests/test_dw_high_level_algorithm.py
\`\`\`

The test is skipped during ordinary unit-test discovery unless explicitly enabled,
so normal CI does not unexpectedly download/run a model or call a cloud provider.
It uses a temporary repository and does not modify the DW project working tree.
A passing result demonstrates model-driven algorithm design for this defined
challenge; it does not prove unrestricted general intelligence or correctness
for every algorithm family.
