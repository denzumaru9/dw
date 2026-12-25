# DW Terminal — Cloudflare Workers AI

## Provider and request path

DW Terminal uses exactly one hosted inference provider: Cloudflare Workers AI through the existing authenticated `dw-memory-worker`.

`Android → Worker mailbox → GitHub Actions runner → authenticated Worker inference route → Workers AI → Worker reply route → Android`

The runner does not call a model provider directly and does not need a Cloudflare API token or Hugging Face token. The Worker pins the model identifier in code. The optional `AI` binding is provisioned through the Cloudflare dashboard only during an approved rollout; it is deliberately omitted from local test configuration so CI cannot open a remote AI session or consume inference quota.

- Model: `@cf/zai-org/glm-4.7-flash`
- Route: `POST /v1/terminal/inference`
- Authentication: existing installation HMAC + replay-protected nonce validation
- Prompt limit: 20,000 characters
- Output limit: 4,000 characters
- Requested generation limit: at most 2,048 tokens
- Failure behavior: fail closed; no Hugging Face, local, or alternate-provider fallback

## Free-plan guardrail

Cloudflare Workers AI currently includes 10,000 Neurons per account per UTC day on Workers Free. This is a shared daily allowance across Workers AI usage in the account, not a separate DW allowance. Exceeding the allowance on Workers Free causes further inference requests to fail until reset; it does not create paid overage on the Free plan. A Workers Paid account can incur charges above the same daily allowance, so the account must remain on Free if the strict no-charge requirement is retained.

Model unit prices and Neuron conversion can change. Check the current Cloudflare Workers AI pricing page and account usage dashboard before increasing output limits or changing the account plan.

## Rollout boundary

Adding the route in source does not deploy or activate inference. During an approved rollout, add a Workers AI binding named `AI` to `dw-memory-worker` in Cloudflare Dashboard → Workers & Pages → Settings → Bindings, then deploy the Worker. Do not enable remote AI bindings in local CI or development. Do not run a live inference request until the owner explicitly approves a cost-controlled runtime test. Existing D1 schema and stored messages are unchanged by this migration.
