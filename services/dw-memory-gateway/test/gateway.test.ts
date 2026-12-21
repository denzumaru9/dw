import { beforeEach, describe, expect, it, vi } from "vitest";
import { handleRequest, MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES, type Env } from "../src/index";
import { sha256Hex } from "../src/auth";
import { verifyGatewaySignature } from "../src/signing";
import { canonicalJson } from "../src/contracts";

const token = "unit-test-installation-token-1234567890";
const gatewayKey = "unit-test-gateway-key-not-for-production-1234567890";

async function makeEvent(installationId = "install-01") {
  const base = {
    schema_version: 1,
    event_id: "00000000-0000-4000-8000-000000000102",
    installation_id: installationId,
    local_sequence: 1,
    event_type: "engineering_task",
    payload: { task_id: "task-02", status: "completed" },
  };
  return { ...base, digest: await sha256Hex(canonicalJson(base)) };
}

describe("DW memory gateway", () => {
  let env: Env;
  let fetcher: ReturnType<typeof vi.fn>;

  function invokeWith(request: Request, targetEnv: Env): Promise<Response> {
    return handleRequest(
      request,
      targetEnv,
      fetcher as unknown as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>,
    );
  }

  function invoke(request: Request): Promise<Response> {
    return invokeWith(request, env);
  }

  beforeEach(async () => {
    env = {
      DW_API_ORIGIN: "https://dw-memory-service.up.railway.app",
      DW_GATEWAY_HMAC_KEY: gatewayKey,
      DW_GATEWAY_KEY_ID: "dw-gateway-v1",
      INSTALLATION_REGISTRY: JSON.stringify({
        installations: [{
          installation_id: "install-01",
          token_sha256: await sha256Hex(token),
          status: "active",
          expires_at: null,
        }],
      }),
      RATE_LIMITER: { limit: vi.fn(async () => ({ success: true })) },
    };
    fetcher = vi.fn(async () => new Response(JSON.stringify({
      accepted: [],
      rejected: [],
    }), { status: 200, headers: { "content-type": "application/json" } }));
  });

  it("validates, rate-limits, signs, and forwards only to the fixed upstream", async () => {
    const event = await makeEvent();
    const request = new Request("https://gateway.example/v1/memory/events:batch", {
      method: "POST",
      headers: {
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({ events: [event] }),
    });
    const response = await invoke(request);
    expect(response.status).toBe(200);
    expect(env.RATE_LIMITER!.limit).toHaveBeenCalledWith({ key: "install-01" });
    expect(fetcher).toHaveBeenCalledTimes(1);
    const [url, init] = fetcher.mock.calls[0] as [RequestInfo | URL, RequestInit];
    expect(String(url)).toBe("https://dw-memory-service.up.railway.app/v1/memory/events:batch");
    expect(init.redirect).toBe("manual");
    const headers = new Headers(init.headers);
    expect(headers.get("authorization")).toBeNull();
    expect(headers.get("x-forwarded-host")).toBeNull();
    expect(headers.get("x-dw-installation-id")).toBe("install-01");
    expect(headers.get("x-dw-gateway-key-id")).toBe("dw-gateway-v1");
    expect(headers.get("x-dw-gateway-signature")).toBeTruthy();
    expect(headers.get("x-dw-gateway-nonce")).toMatch(/^[0-9a-f-]{36}$/i);
    const body = new Uint8Array(init.body as ArrayBuffer);
    expect(headers.get("x-dw-body-sha256")).toBe(await sha256Hex(body));
    expect(await verifyGatewaySignature({
      method: "POST",
      pathAndQuery: "/v1/memory/events:batch",
      timestamp: headers.get("x-dw-gateway-timestamp")!,
      nonce: headers.get("x-dw-gateway-nonce")!,
      bodyDigest: headers.get("x-dw-body-sha256")!,
      installationId: "install-01",
      keyId: "dw-gateway-v1",
      signature: headers.get("x-dw-gateway-signature")!,
      secret: gatewayKey,
    })).toBe(true);
  });

  it("rejects missing authorization before rate limiting or upstream access", async () => {
    const request = new Request("https://gateway.example/v1/memory/sync-state");
    const response = await invoke(request);
    expect(response.status).toBe(401);
    expect(env.RATE_LIMITER!.limit).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects unsupported upload schemas before upstream access", async () => {
    const event = await makeEvent();
    event.schema_version = 2;
    const request = new Request("https://gateway.example/v1/memory/events:batch", {
      method: "POST",
      headers: {
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({ events: [event] }),
    });
    expect((await invoke(request)).status).toBe(400);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects cross-installation event envelopes before upstream access", async () => {
    const event = await makeEvent("install-02");
    const request = new Request("https://gateway.example/v1/memory/events:batch", {
      method: "POST",
      headers: {
        authorization: `Bearer ${token}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({ events: [event] }),
    });
    expect((await invoke(request)).status).toBe(400);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects invalid credentials before rate limiting or upstream access", async () => {
    const request = new Request("https://gateway.example/v1/memory/sync-state", {
      headers: { authorization: "Bearer not-registered" },
    });
    const response = await invoke(request);
    expect(response.status).toBe(401);
    expect(env.RATE_LIMITER!.limit).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("fails closed when rate limiting is unavailable or exceeded", async () => {
    const request = new Request("https://gateway.example/v1/memory/sync-state", {
      headers: { authorization: `Bearer ${token}` },
    });
    const noBinding = { ...env, RATE_LIMITER: undefined };
    expect((await invokeWith(request, noBinding)).status).toBe(503);
    env.RATE_LIMITER = { limit: vi.fn(async () => ({ success: false })) };
    expect((await invoke(request)).status).toBe(429);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects unknown routes, query parameters, and oversized bodies", async () => {
    const auth = { authorization: `Bearer ${token}` };
    expect((await invoke(new Request("https://gateway.example/private", { headers: auth }))).status).toBe(404);
    expect((await invoke(new Request("https://gateway.example/v1/memory/events?after=1&extra=x", { headers: auth }))).status).toBe(400);
    expect((await invoke(new Request("https://gateway.example/v1/memory/sync-state", { method: "POST", headers: auth }))).status).toBe(405);
    const oversized = new Request("https://gateway.example/v1/memory/events:batch", {
      method: "POST",
      headers: { ...auth, "content-type": "application/json" },
      body: "x".repeat(MAX_RESPONSE_BYTES + 1),
    });
    expect((await invoke(oversized)).status).toBe(413);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("rejects download pages above the service response budget", async () => {
    const request = new Request("https://gateway.example/v1/memory/events?after=0&limit=51", {
      headers: { authorization: `Bearer ${token}` },
    });
    const response = await invoke(request);
    expect(response.status).toBe(400);
    expect(env.RATE_LIMITER!.limit).not.toHaveBeenCalled();
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("passes unknown downloaded schemas to the local quarantine layer", async () => {
    fetcher.mockResolvedValueOnce(new Response(JSON.stringify({
      events: [{
        server_sequence: 4,
        envelope: { schema_version: 2, event_id: "future-event" },
      }],
      next_cursor: 4,
      has_more: false,
    }), { status: 200, headers: { "content-type": "application/json" } }));
    const request = new Request("https://gateway.example/v1/memory/events?after=3&limit=10", {
      headers: { authorization: `Bearer ${token}` },
    });
    const response = await invoke(request);
    expect(response.status).toBe(200);
    const result = await response.json();
    expect(result.events[0].envelope.schema_version).toBe(2);
  });

  it("rejects placeholder origins and signing secrets", async () => {
    const authorized = new Request("https://gateway.example/v1/memory/sync-state", {
      headers: { authorization: `Bearer ${token}` },
    });
    expect((await invokeWith(authorized, { ...env, DW_API_ORIGIN: "https://replace-me.invalid" })).status).toBe(503);
    expect((await invokeWith(authorized, { ...env, DW_GATEWAY_HMAC_KEY: "replace-with-a-real-secret-value-long-enough-123456" })).status).toBe(503);
    expect(fetcher).not.toHaveBeenCalled();
  });

  it("redacts upstream errors and refuses redirects", async () => {
    fetcher.mockResolvedValueOnce(new Response("private upstream stack and token", { status: 500 }));
    const request = new Request("https://gateway.example/v1/memory/sync-state", {
      headers: { authorization: `Bearer ${token}` },
    });
    const response = await invoke(request);
    expect(response.status).toBe(502);
    expect(await response.text()).not.toContain("private upstream");
    fetcher.mockResolvedValueOnce(new Response("", { status: 302, headers: { location: "https://attacker.example" } }));
    expect((await invoke(request)).status).toBe(502);
    expect(fetcher).toHaveBeenCalledTimes(2);
  });

  it("redacts malformed, oversized, and timed-out upstream responses", async () => {
    const request = new Request("https://gateway.example/v1/memory/sync-state", {
      headers: { authorization: `Bearer ${token}` },
    });
    fetcher.mockResolvedValueOnce(new Response("not-json", {
      status: 200,
      headers: { "content-type": "application/json" },
    }));
    expect((await invoke(request)).status).toBe(502);
    fetcher.mockResolvedValueOnce(new Response("x".repeat(MAX_REQUEST_BYTES + 1), {
      status: 200,
      headers: { "content-type": "application/json" },
    }));
    expect((await invoke(request)).status).toBe(502);
    fetcher.mockRejectedValueOnce(new DOMException("upstream timed out", "AbortError"));
    const failed = await invoke(request);
    expect(failed.status).toBe(502);
    expect(await failed.text()).not.toContain("upstream timed out");
    fetcher.mockResolvedValueOnce(new Response("private conflict details", { status: 409 }));
    const conflict = await invoke(request);
    expect(conflict.status).toBe(409);
    expect(await conflict.text()).not.toContain("private conflict details");
  });
});
