# ENCEP Offline-First Elite Coding Architecture

## Runtime ownership

1. **Deterministic Worker (DW)** owns task selection, sequencing, retries, durable state, and phase dispatch. It does not invent successful outcomes.
   Before assigning a coding task, DW reconciles `roadmap_evidence.json`: prior work is skipped only when its merge commit is an ancestor of the checked-out branch, every registered source/test blob still matches exactly, required implementation/test markers remain present, and recorded CI evidence is passing. Stale or incomplete evidence never completes a task.
2. **Local Coding Engine** owns repository indexing, task context, bounded patch application, and coordination of implementation tools.
3. **Deterministic engineering tools** provide reproducible evidence: Python AST parsing, compiler/type-checker/language-server discovery, linters, test runners, and build commands.
4. **Recovery and orchestration decisions** remain deterministic: failure classification reads retained worker/validation/reviewer logs, records blocked tasks, and controls dispatch. Recovery diagnosis is deterministic by default and must not delay durable state transitions; local-model diagnosis is available only through an explicit local-only opt-in.
5. **Local Model Runtime** is an optional local inference process for open-ended code generation and bounded code repair. The adapter speaks an OpenAI-compatible chat-completions protocol but accepts only explicit HTTP loopback URLs (localhost or a loopback IP). No remote hostname, HTTPS endpoint, credentials, or automatic cloud fallback is accepted for this provider.
6. **Acceptance Engine** evaluates deterministic findings and command results. A deterministic PASS is deliberately scoped to the checks actually executed; it does not claim product-level functional acceptance.

## External AI policy

Set ENCEP_EXTERNAL_AI_ENABLED=false to exclude all hosted providers, even if their API keys are present in the environment. In that mode:
- only the explicitly configured local model can generate open-ended code and bounded repair candidates;
- task selection, retries, failure classification, blocked-task persistence, acceptance state, and dispatch remain deterministic and never call a model;
- if no local model endpoint is configured, generation fails closed with a provider-unavailable result;
- no code is sent to Gemini, Inferway, Groq, OpenRouter, Cloudflare, or another hosted model;
- deterministic repository analysis and pre-authored deterministic tasks remain available.

Hosted providers are disabled by default in the provider adapter and explicitly disabled in the autonomous workflow. Re-enabling a hosted provider requires an explicit ENCEP_EXTERNAL_AI_ENABLED=true setting outside the default offline workflow.

## Local runtime contract

Configure the model process on the same machine as the worker:

    ENCEP_EXTERNAL_AI_ENABLED=false
    ENCEP_LOCAL_MODEL_URL=http://127.0.0.1:8080/v1/chat/completions
    ENCEP_LOCAL_MODEL=your-local-coder-model
    ENCEP_REVIEW_LOCAL_MODEL=your-distinct-local-review-model
    ENCEP_RUNNER_LABEL=self-hosted

The endpoint must be plain HTTP on a loopback host with an explicit port. Offline review and recovery require a distinct ENCEP_REVIEW_LOCAL_MODEL so the coding model does not review its own work. Bind the model server to loopback, not a public interface. The model server itself is not installed or downloaded automatically: model size, RAM/VRAM needs, and runner persistence must be assessed against the actual host before choosing a model. The default deployment uses a GitHub-hosted ephemeral runner and provisions two small Ollama models locally for that run (`qwen2.5-coder:1.5b` for coding and `qwen2.5:1.5b` for independent review). Model weights are downloaded to the temporary runner; inference requests go only to its loopback endpoint. This avoids requiring a PC or persistent server, but consumes GitHub Actions minutes and the models are intentionally small. A persistent self-hosted runner remains an optional optimization: set `ENCEP_RUNNER_LABEL`, `ENCEP_LOCAL_MODEL_URL`, `ENCEP_LOCAL_MODEL`, and `ENCEP_REVIEW_LOCAL_MODEL` repository variables to use a pre-provisioned host instead. The workflow fails closed if either local model is missing or the model identifiers are identical.

## Toolchain strategy

- Python: built-in AST parser, compileall, and unittest.
- TypeScript/JavaScript: detect and invoke the repository's TypeScript compiler, package scripts, and configured language servers when installed.
- Android/JVM: use Gradle and compiler/test tasks already present in the repository.
- Other languages: add language-specific parser/compiler adapters as the repository actually needs them. Tool discovery is evidence of availability, not proof a tool was run.
- Prefer parser/AST-aware transformations. Do not perform broad regex rewrites on source code.
- All generated patches remain bounded to tracked, allowlisted files and must pass diff, build, tests, security review, and exact-head merge gates.

## Acceptance states

- **PASS**: every configured deterministic check ran and passed, with no blocking AST findings.
- **BLOCKED**: a required check failed, timed out, was unavailable, or a blocking finding exists.
- **NOT RUN**: an optional tool was discovered but not executed.

Never convert unavailable infrastructure into a PASS. Do not remove independent review, tests, or security checks to make autonomous progression appear successful.


## Android remote control

The native Android client is a remote control surface, not the worker host. `DwControlActivity` dispatches `workflow_dispatch` to `autonomous-dev.yml` and reads recent GitHub Actions runs. A repository-scoped fine-grained token is encrypted at rest using an AES-GCM key held by Android Keystore. Network traffic is restricted in the client to the official GitHub API over HTTPS. The Android device never receives local model weights, runner credentials, or model-server secrets.

On a Vivo Y16, use the app to submit a task and inspect run status. The phone does not run inference. By default, GitHub Actions provisions local coder/reviewer models on its temporary runner for each active worker cycle; no external AI provider is used. A separate persistent self-hosted runner can replace this temporary runtime later, but is not required for the default workflow.

## Local model acceptance checklist

Before enabling autonomous generation on a future host, verify all of the following:

- [ ] Either the GitHub-hosted ephemeral Ollama bootstrap completed, or a registered persistent self-hosted runner is online with the configured `ENCEP_RUNNER_LABEL`.
- [ ] The local inference endpoint is loopback-only and responds to the OpenAI-compatible chat-completions contract.
- [ ] `ENCEP_LOCAL_MODEL` and `ENCEP_REVIEW_LOCAL_MODEL` resolve to distinct model identifiers.
- [ ] `ENCEP_EXTERNAL_AI_ENABLED=false` is enforced at workflow and provider-selection layers.
- [ ] An offline coding task completes without any outbound model-provider request.
- [ ] A separate reviewer rejects a deliberately defective test patch and accepts a corrected patch.
- [ ] The acceptance engine records the exact commands, exit codes, changed paths, reviewer verdict, and final commit/PR reference.
- [ ] The workflow cannot advance the roadmap phase when any required check is missing, unavailable, or failed.
