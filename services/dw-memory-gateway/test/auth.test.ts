import { describe, expect, it } from "vitest";
import { sha256Hex, verifyInstallationToken } from "../src/auth";

const token = "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG";
const tokenHash = await sha256Hex(token);

function registry(record: Record<string, unknown>) {
  return JSON.stringify({ installations: [record] });
}

describe("installation credential verifier", () => {
  it("accepts an active registered token without returning the raw token", async () => {
    const result = await verifyInstallationToken(
      `Bearer ${token}`,
      registry({
        installation_id: "install-01",
        token_sha256: tokenHash,
        status: "active",
        expires_at: null,
      }),
      1_800_000_000,
    );
    expect(result).toEqual({ ok: true, installationId: "install-01" });
    expect(JSON.stringify(result)).not.toContain(token);
  });

  it("rejects unknown, revoked, and expired credentials", async () => {
    const unknown = await verifyInstallationToken("Bearer unknown-token", registry({
      installation_id: "install-01",
      token_sha256: tokenHash,
      status: "active",
      expires_at: null,
    }), 1_800_000_000);
    expect(unknown).toMatchObject({ ok: false, status: 401 });

    const revoked = await verifyInstallationToken(`Bearer ${token}`, registry({
      installation_id: "install-01",
      token_sha256: tokenHash,
      status: "revoked",
      expires_at: null,
    }), 1_800_000_000);
    expect(revoked).toMatchObject({ ok: false, status: 403 });

    const expired = await verifyInstallationToken(`Bearer ${token}`, registry({
      installation_id: "install-01",
      token_sha256: tokenHash,
      status: "active",
      expires_at: 1_799_999_999,
    }), 1_800_000_000);
    expect(expired).toMatchObject({ ok: false, status: 401 });
  });

  it("fails closed for missing or malformed registry data", async () => {
    expect(await verifyInstallationToken(`Bearer ${token}`, undefined, 1_800_000_000))
      .toMatchObject({ ok: false, status: 503 });
    expect(await verifyInstallationToken(`Bearer ${token}`, "{not-json", 1_800_000_000))
      .toMatchObject({ ok: false, status: 503 });
  });
});
