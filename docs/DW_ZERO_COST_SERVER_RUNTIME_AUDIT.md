# DW Zero-Cost Server Runtime Audit

Audit date: 2026-12-25  
Repository: `denzumaru9/dw`  
Scope: PR #121 (`feat/direct-runtime-messaging`) versus deployed Cloudflare Worker and `main`.  
No production request was sent. No workflow was dispatched. No secret value was read, changed, or provisioned. No deployment or cutover was performed.

## Executive decision

**Do not merge PR #121 or cut over the live mailbox yet.**

The PR contains a meaningful local-inference proof and the current PR head has five successful CI workflows. However, this does not prove the live Cloudflare message path reaches that PR code. The deployed Worker still has a Workers AI binding, while its Durable Object dispatches GitHub Actions against `ref: main`. The live `main` runner at the audited base commit still contains the Cloudflare Workers AI inference adapter. The PR branch removes that adapter, but is not deployed.

The current GitHub Actions design is event-triggered but still uses an **ephemeral hosted runner**, not a persistent DW server. It can reduce the five-minute wait when dispatch works; it cannot guarantee immediate response or continuous runtime availability.

## 1. Source and deployment findings

### PR branch (head `8e886542314ac8370cb5a5f7e6d0fe0bf05095c2`)

- `llm_provider.py` is local-only. It accepts an explicit HTTP loopback endpoint, rejects redirects, and has no hosted-provider or provider-rotation path.
- `dw_engine/terminal_runner.py` creates the default `ConversationEngine`, which uses that local-only adapter. It processes at most one claimed mailbox message per invocation.
- The runner composes `Runtime`, `TerminalResponder`, and `ConversationEngine`; the acceptance harness also exercises the real Runtime/Unified Brain conversation path.
- `.github/workflows/dw-terminal-runner.yml` starts Ollama on the GitHub-hosted runner, restores/caches the local model, and sets `DW_EXTERNAL_AI_ENABLED=false`. The model server is loopback-only.
- The runner's `RUNNER_TEMP` databases are ephemeral. The runner optionally loads and saves the task-ledger snapshot through the authenticated memory gateway when `DW_TASK_LEDGER_SNAPSHOT_ENABLED=true`.
- `TerminalHub` sends cursor-only WebSocket notifications and attempts a GitHub `workflow_dispatch`. It currently dispatches the workflow on `ref: main`, applies a 10-second cooldown, and silently leaves scheduled processing as fallback when the GitHub token is absent.
- The workflow keeps a five-minute schedule as bounded recovery. It uses `runs-on: ubuntu-latest` and ends after one bounded job. It is not a persistent server.

### Deployed Worker and current `main`

The read-only Cloudflare deployment inspection found the live `dw-memory-worker` has an `AI` binding alongside D1, Durable Object, and rate-limit bindings. The deployment inspection reports logs and traces disabled.

The audited `main` source at base commit `9258fb7fd0b476e663d83476c6004771a021b96f` still contains:
- `_cloudflare_inference()` in `dw_engine/terminal_runner.py`, which calls `/v1/terminal/inference`;
- a Worker `terminal_inference` route that invokes Workers AI; and
- the Workers AI `AI` binding in `services/dw-memory-gateway/cloudflare.config.ts`.

The PR branch removes these paths from its source, but that removal has not been deployed. Since the deployed Durable Object dispatches `ref: main`, the live dispatch path is not yet guaranteed to run the PR's local-only runner. Do not test the live mailbox until the deployed Worker and the workflow ref are aligned with the local-only implementation.

## 2. What has actually been proven

### Real local inference and Brain path

GitHub Actions run **51766678471**, job **160034183467**, completed successfully for commit `8b7d88914e306c272ada4832dfc39a9d0be94e2d`.

The captured acceptance output reports:
- status: `PASS`;
- backend: `local`;
- model: `qwen2.5-coder:1.5b-instruct-q5_0`;
- inference calls: `1`;
- external fallback: `false`;
- request and reply persisted in the isolated mailbox;
- Engineering Memory persisted after database reopen and hash-chain verification passed;
- Task Ledger stale-run recovery, retry, and evidence-bound completion passed;
- terminal reply recovery reused the existing reply without duplicate inference.

This is a valid proof of **one real local model request through the local conversation/Runtime/Unified Brain path in an isolated GitHub-hosted job**. It is not a proof of a real owner message traversing the deployed Cloudflare Worker and returning to a live client.

The acceptance uses isolated temporary SQLite databases. It does not prove persistent Engineering Memory, knowledge, or Brain checkpoints across separate hosted jobs. The task-ledger snapshot adapter exists in the runner, but cross-job D1 snapshot restore/save has not yet been demonstrated end-to-end against the deployed gateway.

### Worker event path

The PR description records Worker tests that sign and submit a synthetic message, persist it to D1, and verify Durable Object notification/dispatch using fake credentials. That proves the code contract with test doubles. It does not prove the production GitHub token is configured, has the required workflow-dispatch permission, or that a production workflow claims and replies to that message.

### Current PR head

At head `8e886542314ac8370cb5a5f7e6d0fe0bf05095c2`, these five PR workflows are green:
- DW Terminal Safe Acceptance
- DW Memory Service
- DW Memory Worker
- DW Engine Validation
- DW Native Engineering Validation

The real local-inference acceptance above ran on earlier commit `8b7d889`, not the current PR head. It should be repeated on the final implementation commit before acceptance is considered current.

## 3. Memory, task ledger, and recovery gaps

| Area | Existing mechanism | Evidence status |
|---|---|---|
| User conversation | Encrypted D1 terminal mailbox; runner reconstructs a bounded recent history | Code and isolated tests; no live round trip |
| Engineering Memory | Local SQLite hash-chained journal | Reopen/hash-chain test passed in one job; cross-job persistence not proven |
| Knowledge store | Local SQLite store | No cross-job continuity proof in this runner path |
| Brain checkpoint/state | Stored through Runtime memory | Hosted runner state is ephemeral; no cross-job proof |
| Task Ledger | SQLite with idempotency, bounded retry, stale-lease recovery; optional D1 snapshot CAS adapter | Local lifecycle acceptance passed; live cross-job snapshot restore/save not proven |
| Terminal reply recovery | Stable `reply:<message-id>` identity and existing-reply reuse | Isolated crash-window acceptance passed |
| Dispatch recovery | Event dispatch plus five-minute scheduled fallback | Synthetic DO test only; live dispatch not proven |

Required additional acceptance:
1. Start a runtime job, persist a conversation turn, memory event, knowledge item, Brain checkpoint, and task-ledger state.
2. Stop/recreate the process or start a separate runtime instance.
3. Restore each required state from its durable store and verify integrity, ordering, and ownership.
4. Retry the same message/idempotency key and prove no duplicate inference or reply.
5. Simulate model timeout and process interruption; prove the task is left recoverable and no false success reply is written.

## 4. Rp0 hosting compatibility

| Candidate | What it offers | Why it is / is not suitable |
|---|---|---|
| GitHub Actions hosted runner | Event/manual workflow execution; current PR proves local Qwen inference on the ephemeral host | Useful fallback and CI acceptance, not a persistent server. Queue/startup delay remains; process and local SQLite disappear after the job. |
| GitHub Codespaces Free | 120 compute hours/month and 15 GB-month storage for personal Free accounts | Good development/test host, not a reliable 24/7 service. Stopping or lifecycle timeout stops processes; free quota is bounded. |
| Render Free Web Service | Free web process for hobby/testing | Not suitable: sleeps after 15 minutes without inbound traffic, cold start is about one minute, and local filesystem data is ephemeral. |
| Oracle Cloud Infrastructure Always Free Ampere A1 | Up to 2 OCPUs, 12 GB RAM, and Always Free block-volume allocation in the home region | Strongest cloud VM candidate for a small local model, but **not accepted as guaranteed production capacity**: region capacity can be unavailable; Oracle may reclaim an A1 instance meeting its seven-day idle thresholds; account setup generally requires phone/card verification. Any account requiring payment details must be handled by a parent/guardian. No account was created and no resource was provisioned. |

AArch64 is a supported target for llama.cpp's CPU build, so an ARM Always Free VM is technically plausible. The current PR bootstrap script is x86_64-only and uses Ollama; it is not yet a validated ARM deployment.

**Conclusion:** no currently verified host in this audit satisfies all three conditions simultaneously: Rp0, persistent availability, and operationally reliable capacity. OCI Always Free is a conditional prototype candidate, not a guaranteed SLA. A user-owned always-on computer/server is the other zero-cloud-cost option, but its availability has not been established. Do not substitute the phone.

## 5. Recommended runtime architecture

Keep Cloudflare as the transport/persistence layer and move inference to a persistent off-device DW server:

1. Client sends the existing authenticated, encrypted message to the Worker.
2. Worker stores the message in D1 and emits a cursor-only notification through the owner-scoped Durable Object.
3. A persistent DW server maintains an outbound authenticated WebSocket connection to the existing Worker stream. It does not expose a public inference port.
4. On a new cursor, the DW server claims the message through the existing authenticated gateway contract.
5. The server loads durable conversation context and approved memory, registers/updates the task in the durable task ledger, and invokes the Brain conversation capability.
6. Brain calls the local loopback-only DW inference adapter. A pinned local model is served by llama.cpp/Ollama on the same host; no external inference endpoint or fallback is configured.
7. The server persists the reply and state, then submits the reply through the authenticated gateway. The client receives the reply notification and fetches the encrypted message.
8. GitHub Actions remains a manual/scheduled recovery tool only after a runtime-active lease is implemented and tested. It must not compete with a healthy persistent consumer.

The Durable Object currently supports cursor notifications but does not yet expose a distinct runtime-consumer lease/heartbeat. That is needed to make the persistent server the primary consumer and to suppress unnecessary GitHub dispatch while it is healthy. A narrowly scoped runtime identity/credential and its secure provisioning path must be designed without weakening the existing HMAC/authentication boundary. No credentials were created or changed in this audit.

## 6. Acceptance gates before merge

- [ ] Final PR head has a fresh real local inference acceptance run.
- [ ] Production Worker source/configuration is aligned with the local-only branch; deployed AI binding and inference route are absent.
- [ ] Persistent off-device Linux server is provisioned strictly within a verified Rp0 allocation; no phone runtime and no external inference.
- [ ] Runtime process starts automatically, stays healthy, reconnects after network loss, and does not expose the model port publicly.
- [ ] A synthetic owner-authorized message traverses the deployed Worker → Durable Object notification → persistent DW runtime → Brain → local inference → authenticated reply → client retrieval.
- [ ] Evidence proves the selected backend is `local` and no external inference request was made.
- [ ] Memory, knowledge, Brain checkpoint, and task ledger survive a separate process/job restart.
- [ ] Duplicate delivery/idempotency, stale leases, timeout, crash-after-reply, and recovery are tested against durable state.
- [ ] Scheduled GitHub Runner is not needed for a normal message; it remains only as a safe fallback/recovery path.
- [ ] Security, HMAC, encryption, rate limits, audit, and privilege tests remain green.

Until every gate passes, PR #121 remains Draft and unmerged. No deployment, secret changes, live mailbox test, or cutover is authorized by this audit.
