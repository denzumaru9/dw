import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { createBoundedResponse, handleMemoryRequest, type Env } from "../src/worker";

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

  it("reports unavailable readiness when required D1/keyring bindings are missing", async () => {
    const limitedEnv = { RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), limitedEnv);
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "not_ready" });
  });



  it("fails readiness closed when the required schema objects are incomplete", async () => {
    const baseDb = workerEnv.DB;
    const incompleteDb = {
      prepare(sql: string) {
        if (sql.includes("sqlite_master")) {
          return { all: async () => ({ success: true, results: [], meta: { changes: 0 } }) };
        }
        return baseDb.prepare(sql);
      },
      batch: baseDb.batch.bind(baseDb),
    };
    const testEnv = {
      ...workerEnv,
      DB: incompleteDb,
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;

    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), testEnv);
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "not_ready" });
  });

  it("fails readiness closed when the schema fingerprint does not match", async () => {
    const baseDb = workerEnv.DB;
    const mismatchedDb = {
      prepare(sql: string) {
        if (sql.includes("SELECT schema_fingerprint")) {
          return { first: async () => ({ schema_fingerprint: "synthetic-wrong-fingerprint" }) };
        }
        return baseDb.prepare(sql);
      },
      batch: baseDb.batch.bind(baseDb),
    };
    const testEnv = {
      ...workerEnv,
      DB: mismatchedDb,
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;

    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), testEnv);
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({ error: "schema_version_mismatch" });
  });

  it("does not expose rate-limiter exception details in readiness responses", async () => {
    const privateToken = "synthetic-gateway-token-DO-NOT-LEAK";
    const privateMessage = "synthetic-owner-message-DO-NOT-LEAK";
    const testEnv = {
      RATE_LIMITER: {
        limit: async () => {
          throw new Error(`private provider detail ${privateToken} ${privateMessage}`);
        },
      },
    } as unknown as Env;

    const response = await handleMemoryRequest(new Request("https://dw.example/v1/ready"), testEnv);
    const rendered = await response.text();
    expect(response.status).toBe(503);
    expect(rendered).toBe(JSON.stringify({ error: "rate_limiter_unavailable" }));
    expect(rendered).not.toContain(privateToken);
    expect(rendered).not.toContain(privateMessage);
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

  it("keeps new Terminal sessions ephemeral until the first accepted message", async () => {
    const db = workerEnv.DB;
    const testEnv = { ...workerEnv, TERMINAL_HUB: undefined };
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `sessions-${id}`;
    const ownerId = `owner-${id}`;
    const token = `terminal-sessions-${id}-credential`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const invoke = async (method: string, path: string, payload = "") => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
      const signature = await signGatewayRequest({
        method, pathAndQuery: path, timestamp, nonce, bodyDigest,
        installationId, keyId: "installation-v1", secret: token,
      });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method,
        headers: {
          authorization: `Bearer ${token}`,
          ...(method === "POST" ? { "content-type": "application/json" } : {}),
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp,
          "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest,
          "x-dw-gateway-signature": signature,
        },
        ...(method === "POST" ? { body: payload } : {}),
      }), testEnv);
    };

    const created = await invoke("POST", "/v1/terminal/sessions/new", "{}");
    expect(created.status).toBe(201);
    const createdBody = await created.json() as { session: { session_id: string; title: string } };
    expect(createdBody.session.session_id).toMatch(/^[0-9a-f-]{36}$/i);
    expect(createdBody.session.title).toBe("Percakapan baru");

    const listedBeforeMessage = await invoke("GET", "/v1/terminal/sessions");
    expect(listedBeforeMessage.status).toBe(200);
    const beforeBody = await listedBeforeMessage.json() as { sessions: Array<{ session_id: string }> };
    expect(beforeBody.sessions.map((item) => item.session_id)).not.toContain(createdBody.session.session_id);

    const rejectedEmptyMessage = await invoke("POST", "/v1/terminal/messages", JSON.stringify({
      message_id: `empty-message:${id}`,
      session_id: createdBody.session.session_id,
      text: "   ",
    }));
    expect(rejectedEmptyMessage.status).toBe(400);
    const listedAfterRejectedMessage = await invoke("GET", "/v1/terminal/sessions");
    const afterRejectedBody = await listedAfterRejectedMessage.json() as { sessions: Array<{ session_id: string }> };
    expect(afterRejectedBody.sessions.map((item) => item.session_id)).not.toContain(createdBody.session.session_id);

    const messageId = `first-message:${id}`;
    const sent = await invoke("POST", "/v1/terminal/messages", JSON.stringify({
      message_id: messageId,
      session_id: createdBody.session.session_id,
      text: "Percakapan pertama",
    }));
    expect(sent.status).toBe(202);

    const listedAfterMessage = await invoke("GET", "/v1/terminal/sessions");
    expect(listedAfterMessage.status).toBe(200);
    const afterBody = await listedAfterMessage.json() as { sessions: Array<{ session_id: string }> };
    expect(afterBody.sessions.map((item) => item.session_id)).toContain(createdBody.session.session_id);

    await db.prepare("DELETE FROM dw_terminal_messages WHERE owner_id=? AND installation_id=?").bind(ownerId, installationId).run();
    await db.prepare("DELETE FROM dw_terminal_sessions WHERE owner_id=? AND installation_id=?").bind(ownerId, installationId).run();
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(installationId).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id=?").bind(installationId).run();
  });

  it("isolates terminal history between installations owned by the same owner", async () => {
    const db = workerEnv.DB;
    const testEnv = { ...workerEnv, TERMINAL_HUB: undefined };
    const id = crypto.randomUUID().replace(/-/g, "");
    const ownerId = `shared-owner-${id}`;
    const installationA = `install-a-${id}`;
    const installationB = `install-b-${id}`;
    const tokenA = `terminal-a-${id}-credential`;
    const tokenB = `terminal-b-${id}-credential`;
    for (const [installationId, token] of [[installationA, tokenA], [installationB, tokenB]]) {
      await db.prepare(
        "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
      ).bind(installationId, ownerId, await sha256Hex(token)).run();
    }

    const invoke = async (installationId: string, token: string, method: string, path: string, payload = "") => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
      const signature = await signGatewayRequest({
        method, pathAndQuery: path, timestamp, nonce, bodyDigest,
        installationId, keyId: "installation-v1", secret: token,
      });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method,
        headers: {
          authorization: `Bearer ${token}`,
          ...(method === "POST" ? { "content-type": "application/json" } : {}),
          "x-dw-installation-id": installationId,
          "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp,
          "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest,
          "x-dw-gateway-signature": signature,
        },
        ...(method === "POST" ? { body: payload } : {}),
      }), testEnv);
    };

    const created = await invoke(installationB, tokenB, "POST", "/v1/terminal/sessions/new", "{}");
    expect(created.status).toBe(201);
    const sessionBody = await created.json() as { session: { session_id: string } };
    const sessionId = sessionBody.session.session_id;
    const sent = await invoke(
      installationB, tokenB, "POST", "/v1/terminal/messages",
      JSON.stringify({ message_id: `owner-message-${id}`, session_id: sessionId, text: "synthetic installation isolation" }),
    );
    expect(sent.status).toBe(202);

    const ownerHistory = await invoke(
      installationB, tokenB, "GET",
      `/v1/terminal/history?after=0&limit=50&session_id=${sessionId}`,
    );
    expect(ownerHistory.status).toBe(200);
    const ownerBody = await ownerHistory.json() as { messages: Array<{ session_id: string }> };
    expect(ownerBody.messages).toHaveLength(1);

    const otherInstallationHistory = await invoke(
      installationA, tokenA, "GET",
      `/v1/terminal/history?after=0&limit=50&session_id=${sessionId}`,
    );
    // The API intentionally returns 404 rather than disclosing that the
    // session exists under another installation owned by the same Owner.
    expect(otherInstallationHistory.status).toBe(404);
    expect(await otherInstallationHistory.json()).toEqual({ error: "terminal_session_not_found" });

    const otherInstallationAllHistory = await invoke(
      installationA, tokenA, "GET", "/v1/terminal/history?after=0&limit=50",
    );
    expect(otherInstallationAllHistory.status).toBe(200);
    const otherInstallationAllBody = await otherInstallationAllHistory.json() as { messages: Array<{ session_id: string }> };
    expect(otherInstallationAllBody.messages).toHaveLength(0);

    await db.prepare("DELETE FROM dw_terminal_messages WHERE owner_id=? AND installation_id IN (?,?)")
      .bind(ownerId, installationA, installationB).run();
    await db.prepare("DELETE FROM dw_terminal_sessions WHERE owner_id=? AND installation_id IN (?,?)")
      .bind(ownerId, installationA, installationB).run();
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id IN (?,?)")
      .bind(installationA, installationB).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id IN (?,?)")
      .bind(installationA, installationB).run();
  });

  it("stores an authenticated owner message and dispatches the DW runner event", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `test-${id}`;
    const ownerId = `owner-${id}`;
    const token = `terminal-integration-${id}-credential`;
    const messageId = `integration:${id}`;
    const sessionId = crypto.randomUUID();
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();
    await db.prepare(
      "INSERT INTO dw_terminal_sessions (session_id,owner_id,installation_id,title,status) VALUES (?,?,?,'Integration test','active')",
    ).bind(sessionId, ownerId, installationId).run();

    const payload = JSON.stringify({
      message_id: messageId,
      session_id: sessionId,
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
    expect(dispatchUrl).toBe("https://api.github.com/repos/denzumaru9/dw/dispatches");
    expect(JSON.parse(String(dispatchInit.body))).toEqual({ event_type: "dw-terminal-mailbox-message", client_payload: { source: "terminal-hub" } });
    const stored = await db.prepare(
      "SELECT status, direction FROM dw_terminal_messages WHERE owner_id = ? AND client_message_id = ?",
    ).bind(ownerId, messageId).first<{ status: string; direction: string }>();
    expect(stored).toEqual({ status: "pending", direction: "owner_to_dw" });
    const historyPath = `/v1/terminal/history?after=0&limit=50&session_id=${sessionId}`;
    const historyTimestamp = String(Math.floor(Date.now() / 1000));
    const historyNonce = crypto.randomUUID();
    const emptyDigest = await sha256Hex(new Uint8Array());
    const historySignature = await signGatewayRequest({
      method: "GET", pathAndQuery: historyPath, timestamp: historyTimestamp,
      nonce: historyNonce, bodyDigest: emptyDigest, installationId,
      keyId: "installation-v1", secret: token,
    });
    const historyResponse = await handleMemoryRequest(new Request("https://dw.example" + historyPath, {
      headers: {
        authorization: `Bearer ${token}`,
        "x-dw-installation-id": installationId,
        "x-dw-gateway-key-id": "installation-v1",
        "x-dw-gateway-timestamp": historyTimestamp,
        "x-dw-gateway-nonce": historyNonce,
        "x-dw-body-sha256": emptyDigest,
        "x-dw-gateway-signature": historySignature,
      },
    }), legacyEnv);
    expect(historyResponse.status).toBe(200);
    const historyBody = await historyResponse.json() as { messages: Array<{ session_id: string; client_message_id: string }> };
    expect(historyBody.messages).toHaveLength(1);
    expect(historyBody.messages[0]).toMatchObject({ session_id: sessionId, client_message_id: messageId });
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
      new Request("https://dw.example/v1/terminal/history?after=0&limit=101"),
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
      new Request("https://dw.example/v1/terminal/history?before=9007199254740991&limit=100"),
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

  it("allows the microphone for this origin only and asks before first use", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/chat"), env);
    expect(response.headers.get("permissions-policy")).toBe("camera=(), microphone=(self), geolocation=()");
    const html = await response.text();
    expect(html).toContain('id="mic"');
    expect(html).toContain("if (!micConsent)");
    expect(html).toContain("voice.localService");
    expect(html).not.toContain("__ORB_SCRIPT__");
  });

  it("serves the browser chat page when a browser or wrapper appends harmless query strings", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/chat?utm_source=app&ref=home"), env);
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toContain("text/html");
    expect(response.headers.get("cache-control")).toBe("no-store");
  });
});


describe("Gateway security regression invariants", () => {
  it("fails closed when the rate-limiter binding is missing or unavailable", async () => {
    const request = () => new Request(
      "https://dw.example/v1/terminal/history?after=0&limit=50",
      {
        method: "GET",
        headers: { "x-dw-installation-id": "test-owner" },
      },
    );

    const missing = await handleMemoryRequest(request(), env);
    expect(missing.status).toBe(503);
    expect(await missing.json()).toEqual({ error: "rate_limiter_unavailable" });

    const unavailableEnv = {
      RATE_LIMITER: {
        limit: async () => {
          throw new Error("private limiter implementation detail");
        },
      },
    } as unknown as Env;
    const unavailable = await handleMemoryRequest(request(), unavailableEnv);
    expect(unavailable.status).toBe(503);
    expect(await unavailable.json()).toEqual({ error: "rate_limiter_unavailable" });
  });

  it("rejects a replayed HMAC-signed terminal history nonce", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `replay-${id}`;
    const ownerId = `owner-${id}`;
    const token = `gateway-replay-${id}-credential`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const pathAndQuery = "/v1/terminal/history?after=0&limit=50";
    const timestamp = String(Math.floor(Date.now() / 1_000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new Uint8Array());
    const signature = await signGatewayRequest({
      method: "GET",
      pathAndQuery,
      timestamp,
      nonce,
      bodyDigest,
      installationId,
      keyId: "installation-v1",
      secret: token,
    });
    const request = () => new Request(`https://dw.example${pathAndQuery}`, {
      method: "GET",
      headers: {
        authorization: `Bearer ${token}`,
        "x-dw-installation-id": installationId,
        "x-dw-gateway-key-id": "installation-v1",
        "x-dw-gateway-timestamp": timestamp,
        "x-dw-gateway-nonce": nonce,
        "x-dw-body-sha256": bodyDigest,
        "x-dw-gateway-signature": signature,
      },
    });
    const testEnv = {
      ...workerEnv,
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;

    const first = await handleMemoryRequest(request(), testEnv);
    expect(first.status).toBe(200);
    const replay = await handleMemoryRequest(request(), testEnv);
    expect(replay.status).toBe(409);
    expect(await replay.json()).toEqual({ error: "gateway_nonce_replayed" });
  });

  it("keeps security-audit rows append-only and excludes credential/body columns", async () => {
    const db = workerEnv.DB;
    const columns = await db.prepare("PRAGMA table_info(dw_security_audit)").all<{ name: string }>();
    const names = new Set((columns.results || []).map((column: { name: string }) => column.name));
    expect(names.has("token")).toBe(false);
    expect(names.has("bearer_token")).toBe(false);
    expect(names.has("message_body")).toBe(false);
    expect(names.has("body_ciphertext")).toBe(false);

    const requestId = `audit-test-${crypto.randomUUID()}`;
    await db.prepare(
      "INSERT INTO dw_security_audit (installation_id, action, outcome, http_status, request_id, gateway_key_id) VALUES (?, ?, ?, ?, ?, ?)",
    ).bind(null, "test_probe", "accepted", 200, requestId, "installation-v1").run();

    await expect(
      db.prepare("UPDATE dw_security_audit SET outcome = 'tampered' WHERE request_id = ?")
        .bind(requestId).run(),
    ).rejects.toThrow("DW audit records are append-only");
    await expect(
      db.prepare("DELETE FROM dw_security_audit WHERE request_id = ?")
        .bind(requestId).run(),
    ).rejects.toThrow("DW audit records are append-only");
  });
});


describe("Gateway request and capacity bounds", () => {


  it("returns a response exactly at the configured 1 MiB boundary", async () => {
    const limit = 1_048_576;
    const overhead = new TextEncoder().encode(JSON.stringify({ data: "" })).byteLength;
    const exact = createBoundedResponse({ data: "x".repeat(limit - overhead) }, 200, "response-boundary");
    const body = await exact.text();
    expect(exact.status).toBe(200);
    expect(new TextEncoder().encode(body).byteLength).toBe(limit);
    expect(exact.headers.get("x-request-id")).toBe("response-boundary");
  });

  it("replaces responses one byte over 1 MiB with a bounded error", async () => {
    const limit = 1_048_576;
    const overhead = new TextEncoder().encode(JSON.stringify({ data: "" })).byteLength;
    const oversized = createBoundedResponse({ data: "x".repeat(limit - overhead + 1) }, 200, "response-overflow");
    expect(oversized.status).toBe(502);
    expect(await oversized.json()).toEqual({ error: "response_too_large" });
    expect(oversized.headers.get("x-request-id")).toBe("response-overflow");
  });

  it("rejects request bodies larger than the 1 MiB limit before authentication", async () => {
    const allowedEnv = {
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/messages", {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-dw-installation-id": "capacity-test",
        },
        body: "x".repeat(1_048_577),
      }),
      allowedEnv,
    );
    expect(response.status).toBe(413);
    expect(await response.json()).toEqual({ error: "request_too_large" });
  });

  it("rejects terminal history queries above 2 KiB and pages above 50 before authentication", async () => {
    const oversizedQuery = `after=0&limit=50&pad=${"x".repeat(2_100)}`;
    const oversized = await handleMemoryRequest(
      new Request(`https://dw.example/v1/terminal/history?${oversizedQuery}`),
      env,
    );
    expect(oversized.status).toBe(400);
    expect(await oversized.json()).toEqual({ error: "query_too_large" });

    const excessivePage = await handleMemoryRequest(
      new Request("https://dw.example/v1/terminal/history?after=0&limit=101"),
      env,
    );
    expect(excessivePage.status).toBe(400);
    expect(await excessivePage.json()).toEqual({ error: "invalid_query" });
  });

  it("rejects event batches above 100 entries before envelope processing or persistence", async () => {
    const db = workerEnv.DB;
    const id = crypto.randomUUID().replace(/-/g, "");
    const installationId = `batch-cap-${id}`;
    const ownerId = `owner-${id}`;
    const token = `gateway-batch-cap-${id}-credential`;
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const events = Array.from({ length: 101 }, (_, index) => ({ event_id: `over-cap-${id}-${index}` }));
    const payload = JSON.stringify({ events });
    const timestamp = String(Math.floor(Date.now() / 1_000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
    const pathAndQuery = "/v1/memory/events:batch";
    const signature = await signGatewayRequest({
      method: "POST",
      pathAndQuery,
      timestamp,
      nonce,
      bodyDigest,
      installationId,
      keyId: "installation-v1",
      secret: token,
    });
    const testEnv = {
      ...workerEnv,
      RATE_LIMITER: { limit: async () => ({ success: true }) },
    } as unknown as Env;
    const response = await handleMemoryRequest(
      new Request(`https://dw.example${pathAndQuery}`, {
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
      testEnv,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_event_batch" });

    const stored = await db.prepare(
      "SELECT COUNT(*) AS count FROM dw_memory_events WHERE event_id LIKE ?",
    ).bind(`over-cap-${id}-%`).first<{ count: number }>();
    expect(Number(stored?.count || 0)).toBe(0);
  });
  it("enrolls a new owner-scoped installation and returns its credential once", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const rootInstallation = "enroll-root-" + suffix;
    const ownerId = "owner-" + suffix;
    const rootToken = "owner-root-token-" + suffix + "-secure";
    await db.prepare("INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')")
      .bind(rootInstallation, ownerId, await sha256Hex(rootToken)).run();
    const payload = JSON.stringify({ purpose: "android_memory_sync_v1" });
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
    const pathAndQuery = "/v1/installations/enroll";
    const signature = await signGatewayRequest({ method: "POST", pathAndQuery, timestamp, nonce, bodyDigest, installationId: rootInstallation, keyId: "installation-v1", secret: rootToken });
    const testEnv = { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const response = await handleMemoryRequest(new Request("https://dw.example" + pathAndQuery, {
      method: "POST",
      headers: { authorization: "Bearer " + rootToken, "content-type": "application/json", "x-dw-installation-id": rootInstallation, "x-dw-gateway-key-id": "installation-v1", "x-dw-gateway-timestamp": timestamp, "x-dw-gateway-nonce": nonce, "x-dw-body-sha256": bodyDigest, "x-dw-gateway-signature": signature },
      body: payload,
    }), testEnv);
    expect(response.status).toBe(201);
    const issued = await response.json() as { installation_id: string; installation_token: string; key_id: string; credential_delivery: string };
    expect(issued.installation_id).toMatch(/^dw-android-[0-9a-f-]{36}$/);
    expect(issued.installation_token).toMatch(/^[A-Za-z0-9_-]{40,48}$/);
    expect(issued.key_id).toBe("installation-v1");
    expect(issued.credential_delivery).toBe("one_time");
    const row = await db.prepare("SELECT owner_id,token_sha256,status FROM dw_installations WHERE installation_id=?")
      .bind(issued.installation_id).first<{ owner_id: string; token_sha256: string; status: string }>();
    expect(row?.owner_id).toBe(ownerId);
    expect(row?.token_sha256).toBe(await sha256Hex(issued.installation_token));
    expect(row?.status).toBe("active");
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(rootInstallation).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id IN (?, ?)").bind(rootInstallation, issued.installation_id).run();
  });

  it("rejects enrollment without a valid installation signature", async () => {
    const response = await handleMemoryRequest(new Request("https://dw.example/v1/installations/enroll", {
      method: "POST", headers: { "content-type": "application/json", "x-dw-installation-id": "unknown" },
      body: JSON.stringify({ purpose: "android_memory_sync_v1" }),
    }), { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env);
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "gateway_auth_invalid" });
  });
  it("revokes only another installation owned by the authenticated Owner", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const rootInstallation = "dw-android-" + crypto.randomUUID();
    const ownerId = "owner-" + suffix;
    const rootToken = "owner-root-token-" + suffix + "-secure";
    const childInstallation = "dw-android-" + crypto.randomUUID();
    const childToken = "child-token-" + suffix + "-secure-credential";
    await db.prepare("INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')")
      .bind(rootInstallation, ownerId, await sha256Hex(rootToken)).run();
    await db.prepare("INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')")
      .bind(childInstallation, ownerId, await sha256Hex(childToken)).run();
    const testEnv = { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const invokeSigned = async (method: string, path: string, installationId: string, token: string, payload: string) => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(payload));
      const signature = await signGatewayRequest({ method, pathAndQuery: path, timestamp, nonce, bodyDigest, installationId, keyId: "installation-v1", secret: token });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method,
        headers: { authorization: "Bearer " + token, "content-type": "application/json", "x-dw-installation-id": installationId, "x-dw-gateway-key-id": "installation-v1", "x-dw-gateway-timestamp": timestamp, "x-dw-gateway-nonce": nonce, "x-dw-body-sha256": bodyDigest, "x-dw-gateway-signature": signature },
        body: payload,
      }), testEnv);
    };
    const revoke = await invokeSigned("POST", "/v1/installations/revoke", rootInstallation, rootToken, JSON.stringify({ installation_id: childInstallation }));
    expect(revoke.status).toBe(200);
    expect(await revoke.json()).toEqual({ installation_id: childInstallation, status: "revoked" });
    const revokedAttempt = await invokeSigned("POST", "/v1/terminal/messages", childInstallation, childToken, JSON.stringify({ message_id: "revoked-test-" + suffix, text: "should be rejected" }));
    expect(revokedAttempt.status).toBe(403);
    expect(await revokedAttempt.json()).toEqual({ error: "installation_revoked" });
    const selfRevoke = await invokeSigned("POST", "/v1/installations/revoke", rootInstallation, rootToken, JSON.stringify({ installation_id: rootInstallation }));
    expect(selfRevoke.status).toBe(409);
    expect(await selfRevoke.json()).toEqual({ error: "cannot_revoke_current_installation" });
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(rootInstallation).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id IN (?, ?)").bind(rootInstallation, childInstallation).run();
  });
  it("lists only installations belonging to the authenticated Owner without exposing credential hashes", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const rootInstallation = "dw-android-" + crypto.randomUUID();
    const childInstallation = "dw-android-" + crypto.randomUUID();
    const otherInstallation = "dw-android-" + crypto.randomUUID();
    const ownerId = "inventory-owner-" + suffix;
    const rootToken = "inventory-root-token-" + suffix + "-secret";
    await db.prepare("INSERT INTO dw_installations (installation_id,owner_id,token_sha256,status) VALUES (?,?,?,'active')")
      .bind(rootInstallation, ownerId, await sha256Hex(rootToken)).run();
    await db.prepare("INSERT INTO dw_installations (installation_id,owner_id,token_sha256,status) VALUES (?,?,?,'active')")
      .bind(childInstallation, ownerId, await sha256Hex("child-" + suffix)).run();
    await db.prepare("INSERT INTO dw_installations (installation_id,owner_id,token_sha256,status) VALUES (?,?,?,'active')")
      .bind(otherInstallation, "other-owner-" + suffix, await sha256Hex("other-" + suffix)).run();
    const timestamp = String(Math.floor(Date.now() / 1000));
    const nonce = crypto.randomUUID();
    const bodyDigest = await sha256Hex(new Uint8Array());
    const path = "/v1/installations";
    const signature = await signGatewayRequest({ method: "GET", pathAndQuery: path, timestamp, nonce,
      bodyDigest, installationId: rootInstallation, keyId: "installation-v1", secret: rootToken });
    const testEnv = { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const result = await handleMemoryRequest(new Request("https://dw.example" + path, {
      method: "GET",
      headers: { authorization: "Bearer " + rootToken, "x-dw-installation-id": rootInstallation,
        "x-dw-gateway-key-id": "installation-v1", "x-dw-gateway-timestamp": timestamp,
        "x-dw-gateway-nonce": nonce, "x-dw-body-sha256": bodyDigest, "x-dw-gateway-signature": signature },
    }), testEnv);
    expect(result.status).toBe(200);
    const payload = await result.json() as { installations: Array<Record<string, unknown>>; active_count: number; maximum_active: number };
    expect(payload.installations).toHaveLength(2);
    expect(payload.installations.map((item) => item.installation_id).sort()).toEqual([rootInstallation, childInstallation].sort());
    expect(payload.installations.find((item) => item.installation_id === rootInstallation)?.is_current).toBe(true);
    expect(payload.installations.every((item) => !("token_sha256" in item))).toBe(true);
    expect(payload.active_count).toBe(2);
    expect(payload.maximum_active).toBe(8);
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(rootInstallation).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id IN (?,?,?)")
      .bind(rootInstallation, childInstallation, otherInstallation).run();
  });

  it("persists allowlisted execution traces for the authenticated Owner only", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "trace-" + suffix;
    const ownerId = "trace-owner-" + suffix;
    const token = "trace-integration-token-" + suffix + "-secure";
    await db.prepare("INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')")
      .bind(installationId, ownerId, await sha256Hex(token)).run();
    const testEnv = { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const signed = async (method: "GET" | "POST", path: string, body?: string) => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(body || ""));
      const signature = await signGatewayRequest({ method, pathAndQuery: path, timestamp, nonce, bodyDigest,
        installationId, keyId: "installation-v1", secret: token });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method,
        headers: { authorization: "Bearer " + token, ...(body ? { "content-type": "application/json" } : {}),
          "x-dw-installation-id": installationId, "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp, "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest, "x-dw-gateway-signature": signature },
        body: body || undefined,
      }), testEnv);
    };
    const event = { event: "inference_started", message_id: 77, run_id: "run-77",
      provider: "inferway", model: "qwen/test-model", runtime_kind: "github_actions_ephemeral" };
    const memoryEvents = [
      { event: "context_loaded", message_id: 77, run_id: "run-77",
        status: "memory_retrieved", char_count: 420 },
      { event: "context_loaded", message_id: 78, run_id: "run-78",
        status: "memory_no_match", char_count: 0 },
    ];
    const write = await signed("POST", "/v1/terminal/runner/traces",
      JSON.stringify({ events: [event, ...memoryEvents] }));
    expect(write.status).toBe(201);
    expect(await write.json()).toEqual({ accepted: 3 });
    const read = await signed("GET", "/v1/terminal/traces?after=0&limit=20");
    expect(read.status).toBe(200);
    const payload = await read.json() as { traces: Array<Record<string, unknown>> };
    expect(payload.traces).toHaveLength(3);
    expect(payload.traces[0]).toMatchObject({ message_id: 77, run_id: "run-77", event: "inference_started", provider: "inferway" });
    expect(payload.traces.map((item) => item.event)).toEqual([
      "inference_started", "context_loaded", "context_loaded",
    ]);
    expect(JSON.stringify(payload)).not.toContain("prompt");
    const invalid = await signed("POST", "/v1/terminal/runner/traces", JSON.stringify({ events: [{ ...event, prompt: "private message" }] }));
    expect(invalid.status).toBe(400);
    await db.prepare("DELETE FROM dw_terminal_execution_traces WHERE owner_id=?").bind(ownerId).run();
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(installationId).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id=?").bind(installationId).run();
  });

  it("stores owner feedback only for a processed conversation reply", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "feedback-" + suffix;
    const ownerId = "feedback-owner-" + suffix;
    const token = "feedback-integration-token-" + suffix + "-secure";
    await db.prepare("INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')")
      .bind(installationId, ownerId, await sha256Hex(token)).run();
    const testEnv = { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env;
    const signed = async (method: "GET" | "POST", path: string, body?: string) => {
      const timestamp = String(Math.floor(Date.now() / 1000));
      const nonce = crypto.randomUUID();
      const bodyDigest = await sha256Hex(new TextEncoder().encode(body || ""));
      const signature = await signGatewayRequest({ method, pathAndQuery: path, timestamp, nonce, bodyDigest,
        installationId, keyId: "installation-v1", secret: token });
      return handleMemoryRequest(new Request("https://dw.example" + path, {
        method, headers: { authorization: "Bearer " + token, ...(body ? { "content-type": "application/json" } : {}),
          "x-dw-installation-id": installationId, "x-dw-gateway-key-id": "installation-v1",
          "x-dw-gateway-timestamp": timestamp, "x-dw-gateway-nonce": nonce,
          "x-dw-body-sha256": bodyDigest, "x-dw-gateway-signature": signature },
        body: body || undefined,
      }), testEnv);
    };
    const digest = "a".repeat(64);
    await db.prepare("INSERT INTO dw_terminal_messages (owner_id,installation_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,status) VALUES (?,?, 'owner_to_dw', ?, ?, ?, 'test-v1', ?, 'processed')")
      .bind(ownerId, installationId, "web:feedback-" + suffix, new Uint8Array([1]), new Uint8Array(12), digest).run();
    const ownerRow = await db.prepare("SELECT id FROM dw_terminal_messages WHERE owner_id=? AND client_message_id=?")
      .bind(ownerId, "web:feedback-" + suffix).first<{id:number}>();
    expect(ownerRow).toBeTruthy();
    const actualMessageId = Number(ownerRow?.id);
    await db.prepare("INSERT INTO dw_terminal_messages (owner_id,installation_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,status) VALUES (?,?, 'dw_to_owner', ?, ?, ?, 'test-v1', ?, 'delivered')")
      .bind(ownerId, installationId, "reply:" + actualMessageId, new Uint8Array([2]), new Uint8Array(12), digest).run();
    const body = JSON.stringify({ message_id: actualMessageId, rating: "too_long", response_sha256: digest, response_chars: 120 });
    const write = await signed("POST", "/v1/terminal/feedback", body);
    expect(write.status).toBe(201);
    expect(await write.json()).toMatchObject({ recorded: true, rating: "too_long" });
    const summary = await signed("GET", "/v1/terminal/feedback/summary");
    expect(summary.status).toBe(200);
    expect(await summary.json()).toMatchObject({ ratings: { too_long: 1 }, window_days: 30 });
    const invalid = await signed("POST", "/v1/terminal/feedback", JSON.stringify({
      message_id: 999999, rating: "helpful", response_sha256: digest, response_chars: 80,
    }));
    expect(invalid.status).toBe(404);
    await db.prepare("DELETE FROM dw_terminal_feedback WHERE owner_id=?").bind(ownerId).run();
    await db.prepare("DELETE FROM dw_terminal_messages WHERE owner_id=?").bind(ownerId).run();
    await db.prepare("DELETE FROM dw_gateway_nonces WHERE installation_id=?").bind(installationId).run();
    await db.prepare("DELETE FROM dw_installations WHERE installation_id=?").bind(installationId).run();
  });

});
