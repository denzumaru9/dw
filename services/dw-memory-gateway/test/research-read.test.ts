import { env as workerEnv } from "cloudflare:test";
import { describe, expect, it, vi } from "vitest";
import { sha256Hex } from "../src/auth";
import { signGatewayRequest } from "../src/signing";
import { handleMemoryRequest, type Env } from "../src/worker";

async function signedReadRequest(sourceUrl: string, token: string, installationId: string) {
  const path = "/v1/research/read?url=" + encodeURIComponent(sourceUrl);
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

async function registerInstallation(installationId: string, ownerId: string, token: string) {
  await workerEnv.DB.prepare(
    "INSERT INTO dw_installations (installation_id, owner_id, token_sha256, status) VALUES (?, ?, ?, 'active')",
  ).bind(installationId, ownerId, await sha256Hex(token)).run();
}

describe("authenticated bounded public source reader", () => {
  it("extracts readable page text and removes executable markup", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "reader-" + suffix;
    const ownerId = "reader-owner-" + suffix;
    const token = "reader-token-" + suffix + "-credential";
    await registerInstallation(installationId, ownerId, token);
    vi.stubGlobal("fetch", vi.fn(async () => new Response(
      "<html><head><title>Primary documentation</title><script>secret()</script></head>" +
      "<body><main><h1>Primary documentation</h1><p>" +
      "This public documentation explains the subject with enough text to be useful for research and evidence synthesis. " +
      "The page includes additional context, definitions, and limitations for a careful reader. " +
      "</p></main></body></html>",
      { status: 200, headers: { "content-type": "text/html; charset=utf-8" } },
    )));
    try {
      const response = await handleMemoryRequest(
        await signedReadRequest("https://docs.example.org/guide", token, installationId),
        { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env,
      );
      expect(response.status).toBe(200);
      const body = await response.json() as { title: string; text: string; url: string };
      expect(body.title).toBe("Primary documentation");
      expect(body.text).toContain("public documentation explains");
      expect(body.text).not.toContain("secret()");
      expect(body.url).toBe("https://docs.example.org/guide");
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("rejects private-address targets before fetching", async () => {
    const upstream = vi.fn();
    vi.stubGlobal("fetch", upstream);
    try {
      const response = await handleMemoryRequest(
        new Request("https://dw.example/v1/research/read?url=" + encodeURIComponent("https://127.0.0.1/private")),
        {} as Env,
      );
      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({ error: "invalid_source_url" });
      expect(upstream).not.toHaveBeenCalled();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("blocks redirects to private addresses", async () => {
    const suffix = crypto.randomUUID().replace(/-/g, "");
    const installationId = "reader-redirect-" + suffix;
    const ownerId = "reader-redirect-owner-" + suffix;
    const token = "reader-redirect-token-" + suffix + "-credential";
    await registerInstallation(installationId, ownerId, token);
    const upstream = vi.fn(async () => new Response(null, {
      status: 302,
      headers: { location: "https://127.0.0.1/private" },
    }));
    vi.stubGlobal("fetch", upstream);
    try {
      const response = await handleMemoryRequest(
        await signedReadRequest("https://docs.example.org/redirect", token, installationId),
        { ...workerEnv, RATE_LIMITER: { limit: async () => ({ success: true }) } } as unknown as Env,
      );
      expect(response.status).toBe(502);
      expect(await response.json()).toEqual({ error: "source_redirect_blocked" });
      expect(upstream).toHaveBeenCalledTimes(1);
    } finally {
      vi.unstubAllGlobals();
    }
  });
});
