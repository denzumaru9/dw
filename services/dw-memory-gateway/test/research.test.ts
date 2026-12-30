import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { handleMemoryRequest, type Env } from "../src/worker";

async function signedResearchRequest(query: string, token: string, installationId: string) {
  const path = "/v1/research/search?q=" + encodeURIComponent(query) + "&limit=3";
  const timestamp = String(Math.floor(Date.now() / 1000));
  const nonce = crypto.randomUUID();
  const digest = await sha256Hex(new Uint8Array());
  const signature = await signGatewayRequest({
    method: "GET", pathAndQuery: path, timestamp, nonce, bodyDigest: digest,
    installationId, keyId: "installation-v1", secret: token,
  });
  return new Request("https://dw.example" + path, {
    headers: {
      authorization: "Bearer " + token,
      "x-dw-installation-id": installationId,
      "x-dw-gateway-key-id": "installation-v1",
      "x-dw-gateway-timestamp": timestamp,
      "x-dw-gateway-nonce": nonce,
      "x-dw-body-sha256": digest,
      "x-dw-gateway-signature": signature,
    },
  });
}

describe("authenticated D1-backed web research", () => {
  it("rejects malformed search queries before authentication", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/research/search?q=x&limit=3"),
      {} as Env,
    );
    expect(response.status).toBe(400);
    expect(await response.json()).toEqual({ error: "invalid_query" });
  });

  it("blocks restricted topics with actual word boundaries before authentication", async () => {
    const blocked = await handleMemoryRequest(
      new Request("https://dw.example/v1/research/search?q=how%20to%20make%20a%20gun&limit=3"),
      {} as Env,
    );
    expect(blocked.status).toBe(403);
    expect(await blocked.json()).toEqual({ error: "research_topic_restricted" });

    const safeSubstring = await handleMemoryRequest(
      new Request("https://dw.example/v1/research/search?q=Gunner%20biology&limit=3"),
      { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env,
    );
    expect(safeSubstring.status).toBe(401);
    expect(await safeSubstring.json()).toEqual({ error: "gateway_auth_invalid" });
  });

  it("requires a valid installation signature", async () => {
    const response = await handleMemoryRequest(
      new Request("https://dw.example/v1/research/search?q=Android&limit=3"),
      { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env,
    );
    expect(response.status).toBe(401);
    expect(await response.json()).toEqual({ error: "gateway_auth_invalid" });
  });

  it("falls back to Bing public HTML when DuckDuckGo is unavailable", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "research-fallback-" + suffix;
    const ownerId = "owner-fallback-" + suffix;
    const token = "research-fallback-" + suffix + "-credential";
    await workerEnv.DB.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const upstream = vi.fn()
      .mockResolvedValueOnce(new Response("blocked", { status: 403 }))
      .mockResolvedValueOnce(new Response(
        '<?xml version="1.0"?><rss><channel><item><title>HTTP | MDN</title><link>https://developer.mozilla.org/en-US/docs/Web/HTTP</link><description>HTTP is an application protocol for distributed systems.</description></item></channel></rss>',
        { status: 200, headers: { "content-type": "application/rss+xml" } },
      ));
    vi.stubGlobal("fetch", upstream);
    try {
      const response = await handleMemoryRequest(
        await signedResearchRequest("HTTP protocol overview", token, installationId),
        {
          ...workerEnv,
          RATE_LIMITER: { limit: async () => ({ success: true }) },
        } as unknown as Env,
      );
      expect(response.status).toBe(200);
      const body = await response.json() as { source: string; results: Array<{title:string;snippet:string;url:string}> };
      expect(body.source).toBe("bing_rss");
      expect(body.results).toHaveLength(1);
      expect(body.results[0].title).toContain("HTTP");
      expect(body.results[0].snippet).toContain("application protocol");
      expect(body.results[0].url).toBe("https://developer.mozilla.org/en-US/docs/Web/HTTP");
      expect(upstream).toHaveBeenCalledTimes(2);
      expect(String(upstream.mock.calls[1][0])).toContain("format=rss");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("falls back to Google public HTML when DuckDuckGo and Bing are unavailable", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "research-google-" + suffix;
    const ownerId = "owner-google-" + suffix;
    const token = "research-google-" + suffix + "-credential";
    await workerEnv.DB.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const upstream = vi.fn()
      .mockResolvedValueOnce(new Response("blocked", { status: 403 }))
      .mockResolvedValueOnce(new Response("blocked", { status: 503 }))
      .mockResolvedValueOnce(new Response(
        '<html><a href="/url?q=https%3A%2F%2Fdeveloper.mozilla.org%2Fen-US%2Fdocs%2FWeb%2FHTTP&amp;sa=U"><h3>HTTP | MDN</h3></a><div class="VwiC3b">HTTP is an application protocol for distributed systems.</div></html>',
        { status: 200, headers: { "content-type": "text/html" } },
      ));
    vi.stubGlobal("fetch", upstream);
    try {
      const response = await handleMemoryRequest(
        await signedResearchRequest("HTTP protocol overview Google fallback", token, installationId),
        {
          ...workerEnv,
          RATE_LIMITER: { limit: async () => ({ success: true }) },
        } as unknown as Env,
      );
      expect(response.status).toBe(200);
      const body = await response.json() as { source: string; results: Array<{title:string;snippet:string;url:string}> };
      expect(body.source).toBe("google_html");
      expect(body.results).toHaveLength(1);
      expect(body.results[0].title).toContain("HTTP");
      expect(body.results[0].snippet).toContain("application protocol");
      expect(body.results[0].url).toBe("https://developer.mozilla.org/en-US/docs/Web/HTTP");
      expect(upstream).toHaveBeenCalledTimes(3);
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("returns bounded per-provider diagnostics when all public providers fail", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "research-diagnostics-" + suffix;
    const ownerId = "owner-diagnostics-" + suffix;
    const token = "research-diagnostics-" + suffix + "-credential";
    await workerEnv.DB.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const upstream = vi.fn()
      .mockResolvedValueOnce(new Response("blocked", { status: 403 }))
      .mockResolvedValueOnce(new Response("unavailable", { status: 503 }))
      .mockRejectedValueOnce(new TypeError("network detail must not escape"));
    vi.stubGlobal("fetch", upstream);
    try {
      const response = await handleMemoryRequest(
        await signedResearchRequest("public research diagnostic test", token, installationId),
        { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env,
      );
      expect(response.status).toBe(502);
      const body = await response.json() as {
        error: string;
        provider_diagnostics: Array<{ provider: string; status: string }>;
      };
      expect(body.error).toBe("research_source_unavailable");
      expect(body.provider_diagnostics).toEqual([
        { provider: "duckduckgo_html", status: "http_403" },
        { provider: "bing_rss", status: "http_503" },
        { provider: "google_html", status: "network_error" },
      ]);
      expect(JSON.stringify(body)).not.toContain("network detail");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("rejects oversized upstream research bodies while streaming", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "research-large-" + suffix;
    const ownerId = "owner-large-" + suffix;
    const token = "research-large-" + suffix + "-credential";
    await workerEnv.DB.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    vi.stubGlobal("fetch", vi.fn(async () => new Response("x".repeat(128_001), { status: 200 })));
    try {
      const response = await handleMemoryRequest(
        await signedResearchRequest("Android operating system", token, installationId),
        {
          ...workerEnv,
          RATE_LIMITER: { limit: async () => ({ success: true }) },
        } as unknown as Env,
      );
      expect(response.status).toBe(502);
      expect(await response.json()).toEqual({ error: "research_response_too_large" });
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("retrieves public source extracts and serves the second request from D1 cache", async () => {
    const db = workerEnv.DB;
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "research-" + suffix;
    const ownerId = "owner-" + suffix;
    const token = "research-integration-" + suffix + "-credential";
    await db.prepare(
      "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
    ).bind(installationId, ownerId, await sha256Hex(token)).run();

    const upstream = vi.fn(async () => new Response(
      '<html><a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fdeveloper.mozilla.org%2Fen-US%2Fdocs%2FWeb%2FHTTP">HTTP | MDN</a><a class="result__snippet">HTTP is an application protocol for distributed systems.</a></html>',
      { status: 200, headers: { "content-type": "text/html" } },
    ));
    vi.stubGlobal("fetch", upstream);
    try {
      const env = {
        ...workerEnv,
        RATE_LIMITER: { limit: async () => ({ success: true }) },
      } as unknown as Env;
      const first = await handleMemoryRequest(
        await signedResearchRequest("Android operating system", token, installationId), env,
      );
      expect(first.status).toBe(200);
      const firstBody = await first.json() as { source: string; results: Array<{ title: string; snippet: string; url: string }> };
      expect(firstBody.source).toBe("duckduckgo_html");
      expect(firstBody.results[0].title).toContain("HTTP");
      expect(firstBody.results[0].snippet).toBe("HTTP is an application protocol for distributed systems.");
      expect(firstBody.results[0].url).toBe("https://developer.mozilla.org/en-US/docs/Web/HTTP");

      const second = await handleMemoryRequest(
        await signedResearchRequest("Android operating system", token, installationId), env,
      );
      expect(second.status).toBe(200);
      const secondBody = await second.json() as { source: string };
      expect(secondBody.source).toBe("d1-cache");
      expect(upstream).toHaveBeenCalledTimes(1);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
