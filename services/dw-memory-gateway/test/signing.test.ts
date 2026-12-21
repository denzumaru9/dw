import { describe, expect, it } from "vitest";
import { signGatewayRequest, verifyGatewaySignature } from "../src/signing";

const input = {
  method: "POST",
  pathAndQuery: "/v1/memory/events:batch",
  timestamp: "1800000000",
  nonce: "00000000-0000-4000-8000-000000000201",
  bodyDigest: "a".repeat(64),
  installationId: "install-01",
  keyId: "dw-gateway-v1",
  secret: "4f6b9a1c3d5e7f8091a2b3c4d5e6f708192a3b4c5d6e7f8091a2b3c4d5e6f708",
};

describe("gateway HMAC contract", () => {
  it("signs and verifies the canonical request", async () => {
    const signature = await signGatewayRequest(input);
    expect(await verifyGatewaySignature({ ...input, signature })).toBe(true);
  });

  it("rejects signature mismatch, altered body digest, and altered key id", async () => {
    const signature = await signGatewayRequest(input);
    expect(await verifyGatewaySignature({ ...input, signature, bodyDigest: "b".repeat(64) })).toBe(false);
    expect(await verifyGatewaySignature({ ...input, signature, keyId: "dw-gateway-v2" })).toBe(false);
    expect(await verifyGatewaySignature({ ...input, signature, timestamp: "1" })).toBe(false);
    expect(await verifyGatewaySignature({ ...input, signature, nonce: "00000000-0000-4000-8000-000000000202" })).toBe(false);
    expect(await verifyGatewaySignature({ ...input, signature: "0".repeat(64) })).toBe(false);
  });
});
