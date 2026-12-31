# DW Research Runtime — Upgrade and Acceptance

## Runtime inference for deployed Terminal

The event-driven Cloudflare Terminal gateway dispatches mailbox requests to the GitHub Actions DW Terminal Runner. The runner is ephemeral; it does not host a continuously running model service.

The runner now explicitly selects:
- Provider: \`local\`
- Model: \`qwen2.5-coder:1.5b-instruct-q5_0\`
- Runtime: Ollama with an OpenAI-compatible loopback endpoint
- Endpoint: \`http://127.0.0.1:11434/v1/chat/completions\`
- External inference fallback: disabled
- Inferway key: not required by this workflow

Each job restores the model weights from Actions cache, starts Ollama bound to loopback, verifies the model exists, processes the authenticated mailbox request through DW Brain, and attempts to save the cache even when message processing fails. The first cold run may need to download the model; later runs should reuse cached weights. The runner and model process are destroyed at job completion.

This is local inference on an ephemeral GitHub-hosted runner, not inference on the Android phone and not a permanent model host. The Terminal can be tested end-to-end without enabling Inferway or paid inference.

## Research relevance and evidence assessment

DW Research Agent filters returned search sources against distinctive tokens from the user topic before they enter the evidence bundle. It also checks the relevance of read page content, and records queries that returned no relevant results rather than presenting unrelated pages as research evidence.

The automatic claim assessment is a separate local-model structured pass over the final answer and the selected source evidence. It labels claims:
- \`corroborated\`: model assessment says evidence supports the claim and DW enforces citations from at least two distinct domains
- \`single_source\`: evidence is cited from only one domain
- \`contradicted\`: the model assessment flags conflicting evidence
- \`unverified\`: no valid source IDs or insufficient evidence

These labels describe evidence coverage, not mathematical proof or guaranteed truth. The assessment fails closed: invalid source IDs are removed and claims cannot be marked corroborated with fewer than two domains. A failed assessment is reported as not verified.

## Test sequence

1. Pull request CI: Python regression, Research Agent relevance tests, verifier policy tests, Worker contracts, and local inference acceptance.
2. Live research acceptance: manually dispatch \`DW Live Research Acceptance\` on the selected branch after it is merged/deployed. It sends a fixed public query for Python 3.14, checks result relevance, reads one public HTTPS source through the authenticated Worker gateway, and emits a JSON evidence report. It performs no writes and uses no external model inference.
3. Terminal local-model acceptance: a live owner message is processed by the deployed event-driven runner. Inspect runner trace fields \`provider=local\`, \`model=qwen2.5-coder:1.5b-instruct-q5_0\`, and the resulting mailbox reply. Do not infer success from a workflow configuration alone.
4. Research end-to-end: send a Terminal request such as \`Teliti topik Python 3.14 release notes\`; verify the plan, relevant source URLs, read-source markers, claim assessment footer, and research memory metadata.

A passing PR test is not live internet acceptance. A passing gateway live test is not proof that the model produced a high-quality synthesis. A successful local inference probe is not proof that the deployed Terminal Runner handled a live owner message. Keep those evidence boundaries distinct.

## Operational constraints

- No Inferway, hosted AI, model rotation, or external fallback is enabled by the Terminal Runner workflow.
- Worker remains an authenticated public HTTPS transport and source reader; DW Brain owns planning and synthesis.
- Research and live acceptance are read-only; they do not modify repository, account, or deployment state.
- The runner is ephemeral and depends on GitHub Actions availability, cache restore, and enough time/RAM to load and run the local model.
