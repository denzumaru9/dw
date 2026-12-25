import { describe, expect, it } from "vitest";
import { handleMemoryRequest, type Env } from "../src/worker";

const env = {} as Env;

describe("D1 memory Worker route boundary", () => {
  it("does not expose a hosted AI inference route", async () => {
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
