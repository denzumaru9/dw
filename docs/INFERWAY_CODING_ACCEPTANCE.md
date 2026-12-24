# DW Inferway Qwen4 Coding Acceptance

This is an explicitly manual, opt-in model-backed acceptance test. It is not part
of ordinary pull-request CI and never runs on a schedule.

## What it proves

The test asks the selected model to implement Minimum-Cost Maximum-Flow in a
temporary synthetic Git repository, runs ten protected acceptance tests, and
allows at most two model-driven repair rounds using actual failing-test output.
It verifies that only the implementation file changes and that the protected
tests remain unchanged. The temporary fixture contains no DW application source,
owner memory, credentials, or private project code.

## Model and limits

- Provider: inferway (explicit; no provider rotation or fallback)
- Model: qwen/qwen4-35b-a3b-uncensored
- API: https://api.inferway.ai/v1/chat/completions
- Maximum generated output: 2,048 tokens per request
- Maximum model calls: fifteen (up to five bounded generation attempts for the initial implementation, plus up to five attempts in each of at most two repair rounds)
- Each model request uses only the synthetic task and temporary fixture context.

Inferway currently publishes a 1.5-million-token-equivalents daily free tier for
this model. It also publishes paid rates and may apply account spending limits
after free quota conditions are no longer met. This workflow therefore requires
the operator to confirm that free quota is available and account spending is
capped at USD 0 before starting. Do not select yes unless both conditions
have been checked in the Inferway Console.

## Prerequisites

1. Add the existing Inferway API key as a GitHub Actions repository secret named
   DW_INFERWAY_API_KEY. Do not put the key in a file, workflow input, issue,
   pull-request comment, or chat.
2. In the Inferway Console, verify free quota is available and set/verify a
   USD 0 spending cap so the test cannot fall through to paid usage.
3. Open Actions → DW Inferway Qwen4 Coding Acceptance → Run workflow.
4. Select yes only after verifying the two quota/spend conditions. Selecting
   no skips the model-backed job.

A missing secret fails before any model request. The workflow does not change
repository secrets, account limits, provider defaults, or production settings.
