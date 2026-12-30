import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { handleMemoryRequest, type Env } from "../src/worker";

describe("authenticated Terminal tool execution traces", () => {
  it("persists allowlisted web search tool lifecycle without prompt or result content", async () => {
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = "tool-trace-" + id;
    const ownerId = "owner-" + id;
    const token = "tool-trace-" + id + "-credential";
    await workerEnv.DB.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const payload = JSON.stringify({ events: [
      { event: "tool_started", run_id: "run-1", capability: "internet_research",
        operation: "search_public_information", source: "web_search", outcome: null },
      { event: "tool_completed", run_id: "run-1", capability: "internet_research",
        operation: "search_public_information", source: "web_search", outcome: "success", duration_ms: 123 },
    ] });
    const path = "/v1/terminal/runner/traces";
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const digest = await sha256Hex(new TextEncoder().encode(payload));
    const signature = await signGatewayRequest({
      method: "POST", pathAndQuery: path, timestamp, nonce, bodyDigest: digest,
      installationId, keyId: "installation-v1", secret: token,
    });
    const response = await handleMemoryRequest(new Request("https://dw.example" + path, {
      method: "POST",
      headers: {
        authorization: "Bearer " + token,
        "content-type": "application/json",
        "x-dw-installation-id": installationId,
        "x-dw-gateway-key-id": "installation-v1",
        "x-dw-gateway-timestamp": timestamp,
        "x-dw-gateway-nonce": nonce,
        "x-dw-body-sha256": digest,
        "x-dw-gateway-signature": signature,
      },
      body: payload,
    }), {
      ...workerEnv,
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env);

    expect(response.status).toBe(201);
    expect(await response.json()).toEqual({ accepted: 2 });
    const rows = await workerEnv.DB.prepare(
      "SELECT event,capability,operation,source,outcome FROM dw_terminal_tool_traces WHERE owner_id=? ORDER BY id",
    ).bind(ownerId).all();
    expect(rows.results).toEqual([
      { event: "tool_started", capability: "internet_research", operation: "search_public_information", source: "web_search", outcome: null },
      { event: "tool_completed", capability: "internet_research", operation: "search_public_information", source: "web_search", outcome: "success" },
    ]);
  });
});
