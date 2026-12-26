import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { handleMemoryRequest, type Env } from "../src/worker";

const env = {} as Env;

describe("D1 memory Worker route boundary", () => {
  it("does not expose any hosted inference endpoint", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/inference", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ prompt: "hello" }),
      }),
      env,
    );
    expect(response.status).toBe(404);
    expect(await response.json()).toEqual({ error: "not_found" });
  });

  it("serves minimal unauthenticated liveness without disclosing configuration", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/health"), env);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ok", service: "dw-memory-worker" });
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("rejects unknown routes without exposing internal details", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/internal/config"), env);
    expect(response.status).toBe(404);
    expect(await response.json()).toEqual({ error: "not_found" });
  });

  it("enforces method allowlists before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events:batch", { method: "GET" }),
      env,
    );
    expect(response.status).toBe(405);
    expect(await response.json()).toEqual({ error: "method_not_allowed" });
  });

  it("rate limits public readiness checks before touching D1", async () => {
    const limitedEnv = {
      RATE_LIMITER: { limit: async () => ({ success: false }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), limitedEnv);
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ error: "rate_limited" });
  });

  it("rate limits unauthenticated API traffic before reading the request body", async () => {
    const limitedEnv = {
      RATE_LIMITER: { limit: async () => ({ success: false }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events:batch", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: "not-read",
      }),
      limitedEnv,
    );
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ error: "rate_limited" });
  });

  it("rejects malformed pagination before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events?after=0&limit=51"),
      env,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_query" });
  });

  it("requires authentication for owner terminal messages", async () => {
    const limitedEnv = { RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/messages", {
        method: "POST",
        headers: { "content-type": "application/json", "x-dw-installation-id": "dw-owner" },
        body: JSON.stringify({ message_id: "msg-1", text: "hello" }),
      }),
      limitedEnv,
    );
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "gateway_auth_invalid" });
  });

  it("stores an authenticated owner message and dispatches the DW runner event", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `test-${id}`;
    const ownerId = `owner-${id}`;
    const token = `terminal-integration-${id}-credential`;
    const messageId = `integration:${id}`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const payload = JSON.stringify({
      message_id: messageId,
      text: "synthetic dispatch integration test",
    });
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
    const signature = await signGatewayRequest({
      method: "POST",
      pathAndQuery: "/v1/terminal/messages",
      timestamp,
      nonce,
      bodyDigest,
      installationId,
      keyId: "installation-v1",
      secret: token,
    });
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { handleMemoryRequest, type Env } from "../src/worker";

const env = {} as Env;

describe("D1 memory Worker route boundary", () => {
  it("does not expose any hosted inference endpoint", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/inference", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ prompt: "hello" }),
      }),
      env,
    );
    expect(response.status).toBe(404);
    expect(await response.json()).toEqual({ error: "not_found" });
  });

  it("serves minimal unauthenticated liveness without disclosing configuration", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/health"), env);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({ status: "ok", service: "dw-memory-worker" });
    expect(response.headers.get("cache-control")).toBe("no-store");
  });

  it("rejects unknown routes without exposing internal details", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/internal/config"), env);
    expect(response.status).toBe(404);
    expect(await response.json()).toEqual({ error: "not_found" });
  });

  it("enforces method allowlists before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events:batch", { method: "GET" }),
      env,
    );
    expect(response.status).toBe(405);
    expect(await response.json()).toEqual({ error: "method_not_allowed" });
  });

  it("rate limits public readiness checks before touching D1", async () => {
    const limitedEnv = {
      RATE_LIMITER: { limit: async () => ({ success: false }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), limitedEnv);
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ error: "rate_limited" });
  });

  it("rate limits unauthenticated API traffic before reading the request body", async () => {
    const limitedEnv = {
      RATE_LIMITER: { limit: async () => ({ success: false }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events:batch", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: "not-read",
      }),
      limitedEnv,
    );
    expect(response.status).toBe(429);
    expect(await response.json()).toEqual({ error: "rate_limited" });
  });

  it("rejects malformed pagination before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/memory/events?after=0&limit=51"),
      env,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_query" });
  });

  it("requires authentication for owner terminal messages", async () => {
    const limitedEnv = { RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/messages", {
        method: "POST",
        headers: { "content-type": "application/json", "x-dw-installation-id": "dw-owner" },
        body: JSON.stringify({ message_id: "msg-1", text: "hello" }),
      }),
      limitedEnv,
    );
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "gateway_auth_invalid" });
  });

  it("stores an authenticated owner message and dispatches the DW runner event", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `test-${id}`;
    const ownerId = `owner-${id}`;
    const token = `terminal-integration-${id}-credential`;
    const messageId = `integration:${id}`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const payload = JSON.stringify({
      message_id: messageId,
      text: "synthetic dispatch integration test",
    });
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
    const signature = await signGatewayRequest({
      method: "POST",
      pathAndQuery: "/v1/terminal/messages",
      timestamp,
      nonce,
      bodyDigest,
      installationId,
      keyId: "installation-v1",
      secret: token,
    });
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    const aiRun = vi.fn(async () => ({ response: "legacy inference must not execute" }));
    const legacyEnv = { ...workerEnv, AI: { run: aiRun }, DW_TERMINAL_INFERENCE_MODE: "workers_ai" } as unknown as Env;
    const pending: Promise<unknown>[] = [];
    const executionCtx = { waitUntil: (promise: Promise<unknown>) => pending.push(promise) };

    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/messages", {
        method: "POST",
        headers: {
          authorization: `Bearer ${token}`,
          "content-type": "application/json",
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp,
          "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest,
          "x-dw-gateway-signature": signature,
        },
        body: payload,
      }),
      legacyEnv,
      executionCtx,
    );
    await Promise.all(pending);

    expect(response.status).toBe(202);
    expect(aiRun).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [dispatchUrl, dispatchInit] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(dispatchUrl).toContain("/actions/workflows/dw-terminal-runner.yml/dispatches");
    expect(JSON.parse(String(dispatchInit.body))).toEqual({ ref: "main" });
    const stored = await db.prepare(
      "SELECT status, direction FROM dw_terminal_messages WHERE owner_id = ? AND client_message_id = ?",
    ).bind(ownerId, messageId).first<{ status: string; direction: string }>();
    expect(stored).toEqual({ status: "pending", direction: "owner_to_dw" });
  });


  it("persists an encrypted task-ledger snapshot across independent runner requests", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `snapshot-${id}`;
    const ownerId = `owner-${id}`;
    const token = `snapshot-integration-${id}-credential`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();
    const signed = async (method: "GET" | "POST", path: string, body?: string) => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(body || ""));
      const signature = await signGatewayRequest({
        method, pathAndQuery: path, timestamp, nonce, bodyDigest,
        installationId, keyId: "installation-v1", secret: token,
      });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method,
        headers: {
          authorization: `Bearer ${token}`,
          ...(body ? { "content-type": "application/json" } : {}),
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp,
          "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest,
          "x-dw-gateway-signature": signature,
        },
        body: body || undefined,
      }), workerEnv as unknown as Env);
    };
    const snapshot = { schema_version: 1, tasks: [
      { task_id: "task-ci", idempotency_key: "idem-ci", risk: "normal", approval_required: false,
        approval_ref_hash: null, status: "running", attempts: 1, max_attempts: 2,
        last_error_kind: null, evidence_ref: null, created_at: "2026-12-25T00:00:00+00:00",
        updated_at: "2026-12-25T00:00:00+00:00" },
    ] };
    const saved = await signed("POST", "/v1/memory/snapshots", JSON.stringify({ expected_version: 0, payload: snapshot }));
    expect(saved.status).toBe(201);
    const restoredByFreshRuntime = await signed("GET", "/v1/memory/snapshots/latest");
    expect(restoredByFreshRuntime.status).toBe(200);
    const payload = await restoredByFreshRuntime.json() as { snapshot_version: number; payload: unknown };
    expect(payload.snapshot_version).toBe(1);
    expect(payload.payload).toEqual(snapshot);
    const staleWrite = await signed("POST", "/v1/memory/snapshots", JSON.stringify({ expected_version: 0, payload: snapshot }));
    expect(staleWrite.status).toBe(409);
  });

  it("requires HMAC authentication for the real-time terminal stream", async () => {
    const limitedEnv = { RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/stream", {
        headers: { "x-dw-installation-id": "dw-owner" },
      }),
      limitedEnv,
    );
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "gateway_auth_invalid" });
  });

  it("rejects non-GET terminal stream requests before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/stream", { method: "POST" }),
      env,
    );
    expect(response.status).toBe(405);
    expect(await response.json()).toEqual({ error: "method_not_allowed" });
  });

  it("validates terminal history pagination before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?after=-1&limit=100"),
      env,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_query" });
  });

  it("rejects history pages larger than the supported gateway limit", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?after=0&limit=100"),
      env,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_query" });
  });

  it("accepts reverse history pagination but rejects ambiguous or invalid cursors", async () => {
    const authenticatedBoundaryEnv = {
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;
    const validBefore = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?before=9007199254740991&limit=50"),
      authenticatedBoundaryEnv,
    );
    expect(validBefore.status).toBe(401);
    expect(await validBefore.json()).toEqual({ error: "gateway_auth_invalid" });

    const bothCursors = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?after=0&before=100&limit=50"),
      env,
    );
    expect(bothCursors.status).toBe(400);
    expect(await bothCursors.json()).toEqual({ error: "invalid_query" });

    const invalidBefore = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?before=-1&limit=50"),
      env,
    );
    expect(invalidBefore.status).toBe(400);
    expect(await invalidBefore.json()).toEqual({ error: "invalid_query" });
  });

  it("does not expose runner claim routes through GET", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/runner/claim"),
      env,
    );
    expect(response.status).toBe(405);
    expect(await response.json()).toEqual({ error: "method_not_allowed" });
  });
});


describe("DW Terminal web chat delivery", () => {
  it("serves a same-origin chat page with no-store and a strict nonce CSP", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/chat"), env);
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toContain("text/html");
    expect(response.headers.get("cache-control")).toBe("no-store");
    const csp = response.headers.get("content-security-policy") || "";
    expect(csp).toContain("default-src 'none'");
    expect(csp).toContain("script-src 'nonce-");
    expect(csp).toContain("style-src 'nonce-");
    expect(csp).toContain("connect-src 'self'");
    expect(csp).toContain("frame-ancestors 'none'");
    const html = await response.text();
    expect(html).toContain("DW Terminal");
    expect(html).toContain('id="login-form"');
  });

  it("rejects non-GET methods for the browser chat page", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/chat", { method: "POST" }),
      env,
    );
    expect(response.status).toBe(405);
    expect(await response.json()).toEqual({ error: "method_not_allowed" });
  });
it("uses the existing signed terminal APIs without browser credential persistence or HTML injection", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/chat"), env);
    const html = await response.text();
    expect(html).toContain("/v1/terminal/messages");
    expect(html).toContain("/v1/terminal/history");
    expect(html).toContain("X-DW-Gateway-Signature");
    expect(html).toContain("crypto.subtle.sign");
    expect(html).toContain("body.textContent");
    expect(html).not.toContain("localStorage");
    expect(html).not.toContain("sessionStorage");
    expect(html).not.toContain("innerHTML");
    expect(html).not.toContain("<script src=");
  });

  it("serves the browser chat page when a browser or wrapper appends harmless query strings", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/chat?utm_source=app&ref=home"), env);
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toContain("text/html");
    expect(response.headers.get("cache-control")).toBe("no-store");
  });
});
