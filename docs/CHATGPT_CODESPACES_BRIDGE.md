# DW Secure Bridge — ChatGPT ↔ Codespaces

**Status:** Feasibility and security design; implementation/deployment blocked by ChatGPT account-surface eligibility and lack of an approved live Codespaces execution channel.  
**Owner approval:** The owner approved preparing the design and implementation within the existing DW safety, privacy, and Rp0 rules.  
**Date:** 2026-12-23

## 1. Decision summary

DW will not expose a shell, local model endpoint, Codespaces port, or general-purpose command executor to ChatGPT.

The intended integration is a narrowly scoped Model Context Protocol (MCP) adapter in front of DW's existing owner-authenticated communication/runtime interfaces. The preferred private-network transport is OpenAI Secure MCP Tunnel where the selected ChatGPT/API surface supports it. A public HTTPS MCP endpoint is not the default and must not be created as a workaround.

**Current hard blocker:** OpenAI's current ChatGPT Help Center says custom MCP server connections are available for ChatGPT Business and Enterprise/Edu, and that custom MCP connections are configured on ChatGPT web, not mobile. This owner currently uses ChatGPT Free on Android. Therefore, a custom MCP app cannot currently be installed and used directly from this ChatGPT account/device. Building an MCP server alone would not connect this chat to Codespaces.

References:
- [Connecting custom MCP servers in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)
- [OpenAI: Connect and test your plugin](https://developers.openai.com/plugins/deploy/connect-chatgpt)
- [OpenAI: MCP servers and Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/tools-connectors-mcp)
- [OpenAI: MCP server authentication](https://developers.openai.com/plugins/build/auth)

## 2. Existing DW components to reuse

The current repository already contains:
- `dw_engine/terminal.py`: a bounded owner-authenticated message mailbox and a responder with a small command set. Its HTTP surface is a message transport, not a remote shell.
- `dw_engine/terminal_runner.py`: a one-shot mailbox worker. The owner has instructed that DW Terminal Runner remain disabled/not run; this bridge must not dispatch, enable, or modify that workflow.
- `dw_engine/health.py`: local-only diagnostics that correctly distinguish configured local inference from actual model-process health.
- `dw_engine/runtime.py`: runtime composition and status/evidence surfaces.

The bridge must call narrow, typed service methods. It must not parse natural language into shell commands or bypass the existing runtime authorization model.

## 3. Target architecture

```text
ChatGPT custom MCP client (eligible web/workspace surface only)
                 |
                 | MCP tool calls; user/workspace authentication
                 v
OpenAI Secure MCP Tunnel (preferred private transport)
                 |
                 v
DW MCP adapter (separate, least-privilege process)
                 |
                 | typed calls only; no shell interface
                 v
DW Communication / Runtime API
                 |
          +------+------+
          |             |
       Status         Task ledger
       Health         Approved task IDs
       Evidence       Explicit approval state
          |
          v
Codespaces-local DW runtime and loopback model
```

The tunnel is a transport boundary, not an authorization boundary. The MCP adapter must independently authenticate the caller, authorize each tool, validate every argument, enforce limits, and audit every request.

## 4. Initial tool surface (read-only)

The first version may expose only these read-only tools:

| Tool | Output | Restrictions |
|---|---|---|
| `dw_status` | Runtime state, active component state, current repository/commit identity | No secrets, no environment dump |
| `dw_health` | Implemented local health checks and limitations | Must preserve `not_probed` / `unknown` states |
| `dw_inference_status` | Configured provider/model identifiers and probe status | Never return endpoint credentials or claim configured means healthy |
| `dw_recent_activity` | Bounded, redacted task/event summaries | Fixed maximum page size; no raw private payloads |
| `dw_task_evidence` | Evidence for one existing task ID | Exact ID only; redact secrets and private user content |

No initial tool may:
- run arbitrary shell, Python, scripts, or user-supplied command strings;
- read arbitrary files or environment variables;
- access secrets, tokens, credentials, or private key material;
- start, stop, enable, dispatch, or alter Terminal Runner;
- modify code, permissions, auth/authz, workflow privileges, infrastructure, or production;
- merge, deploy, restore, delete, or mutate user data.

## 5. Later task tools (not part of the first release)

A later release may add a small registry of named, deterministic operations, each with:
- a fixed operation identifier and typed schema (never a shell string);
- a documented read/write classification and risk rating;
- strict argument allowlists, size limits, timeouts, and concurrency limits;
- a unique request ID, expiry, idempotency key, and replay protection;
- an owner approval record bound to the exact operation and arguments;
- append-only audit metadata (actor, timestamp, operation ID, argument digest, approval ID, result, evidence reference);
- fail-closed behavior when authorization, approval, audit persistence, or runtime state is unavailable.

Approval for one task must never authorize another task. No standing approval for arbitrary execution. Security/authentication/authorization, credentials, CI privileges, deployment, destructive operations, and ENCEP resources remain outside this bridge's authority.

## 6. Security requirements

1. **No public terminal:** Do not set Codespaces port visibility to public. Do not publish SSH, shell, model, database, or internal runtime ports.
2. **No model exposure:** The local inference URL remains loopback-only and is never an MCP tool or forwarded port.
3. **Private transport:** Prefer the supported Secure MCP Tunnel. If unavailable, stop; do not silently fall back to a public tunnel or public port.
4. **Authentication:** Use an established OAuth 2.1 identity provider supported by the selected ChatGPT MCP surface. Do not invent a home-grown OAuth provider or place long-lived owner tokens in tool arguments.
5. **Authorization:** Enforce per-tool and per-operation permissions server-side. Client UI approval is an additional confirmation, never a replacement for server-side authorization.
6. **Prompt injection:** Treat all tool arguments, repository text, issue text, logs, and model output as untrusted data. Tool output must not change tool permissions or approval state.
7. **Data minimization:** Return structured summaries and evidence references; redact credentials, environment values, personal data, and unrelated repository content.
8. **Abuse controls:** Bound request size, response size, rate, execution duration, concurrent work, and retained audit metadata.
9. **Replay/idempotency:** Require expiring request identifiers and deduplication for any state-changing operation.
10. **Audit:** Record safe metadata only. Never log bearer tokens, OAuth tokens, secrets, raw environment variables, or private model prompts.
11. **Failure behavior:** Fail closed on expired credentials, unknown tools, malformed schemas, stale approvals, audit failure, rate limits, and unavailable runtime.
12. **Isolation:** No bridge operation may touch ENCEP resources or DW Terminal Runner.

## 7. Rp0 and deployment gate

No paid API, hosting, tunnel, domain, identity provider, or trial with charge risk may be enabled. No Cloudflare resource, DNS record, public endpoint, secret, or production deployment may be created by this design alone.

Before implementation can become operational, all of the following must be true:
- the owner has an eligible ChatGPT surface that supports custom MCP connections, or a separate already-approved zero-cost client is selected;
- the client surface supports the intended private tunnel and authentication flow;
- a zero-cost, supported identity provider is available, or an existing approved owner identity service can be reused;
- Codespaces can run the adapter and tunnel client without exposing a public port;
- the Codespaces lifetime/sleep behavior is acceptable and accurately disclosed;
- the owner approves any required secret enrollment and infrastructure changes separately.

If any item is unavailable, the bridge remains unconnected and no public fallback is permitted.

## 8. Implementation sequence and acceptance

### Stage A — Feasibility (this document)
- Confirm current ChatGPT plan/surface eligibility.
- Map existing DW mailbox, runtime, task ledger, and health interfaces.
- Record blockers and prohibit unsafe workarounds.

### Stage B — Local adapter (future, after client eligibility is resolved)
- Implement a separate MCP adapter over typed DW service methods.
- Add schema, auth, authorization, audit, rate-limit, size-limit, timeout, replay, and redaction tests.
- Keep adapter bind address local-only; no public listener.
- Test protocol initialization, tool discovery, invalid requests, unauthorized requests, and read-only tool behavior in an isolated environment.

### Stage C — Private transport integration (separate approval required)
- Use supported Secure MCP Tunnel only after confirming the account/workspace/client surface and zero-cost conditions.
- Never expose a Codespaces port publicly.
- Verify tunnel authentication, revocation, reconnect behavior, and Codespaces sleep/restart behavior.

### Stage D — Live acceptance
- Prove ChatGPT can call `dw_status` and `dw_health` and receives live, timestamped Codespaces data.
- Prove model configuration and process health are reported separately.
- Prove no shell, file traversal, secret access, Runner control, or unauthorized writes are possible.
- Capture request IDs, sanitized logs, test results, and exact commit SHA.
- Only then mark the integration **Connected**. Until then, status is **Designed / Not connected**.

## 9. Current status

| Capability | Status |
|---|---|
| Existing DW mailbox/runtime surfaces inspected | Implemented (existing repository code; not an MCP integration) |
| ChatGPT Free + Android custom MCP setup | Not available per current OpenAI documentation |
| MCP adapter | Not implemented |
| Secure MCP Tunnel | Not configured or tested |
| Live ChatGPT ↔ Codespaces request | Not tested; no direct terminal access in this session |
| Public terminal/model exposure | Prohibited |
| DW Terminal Runner | Must remain untouched and not run |

**Conclusion:** The safe design is defined, but the owner's current ChatGPT Free/Android surface is a hard product limitation for direct custom MCP installation. Do not build a dormant remote-control service, create public endpoints, or claim connectivity until the client eligibility and private transport gates are resolved.
