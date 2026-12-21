import fixture from "../../../tests/fixtures/dw_gateway_signature.json";
import { describe, expect, it } from "vitest";
import { signGatewayRequest, verifyGatewaySignature } from "../src/signing";

const input = {
  method: "POST",
  pathAndQuery: "/v1/memory/events:batch",
  timestamp: "1800000000",
  nonce: "00000000-0000-4000-8000-000000000201",
  bodyDigest: "44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a",
  installationId: "install-01",
  keyId: "dw-gateway-v1",
  secret: "unit-test-gateway-key-not-for-production-1234567890",
};

describe("gateway HMAC contract", () => {
  it("signs and verifies the canonical request", async () => {
    const signature = await signGatewayRequest(input);
    expect(signature).toBe("c9e4e6c3ff9220def8d4533d610bf5ca7b61aba7b27f0549b6531c3830668559");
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

it("matches the shared Python/Worker HMAC fixture", async () => {
  const signature = await signGatewayRequest({
    method: fixture.method,
    pathAndQuery: fixture.path_and_query,
    timestamp: fixture.timestamp,
    nonce: fixture.nonce,
    bodyDigest: fixture.body_digest,
    installationId: fixture.installation_id,
    keyId: fixture.key_id,
    secret: fixture.secret,
  });
  expect(signature).toBe(fixture.signature);
});
