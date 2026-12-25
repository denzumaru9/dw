import { sha256Hex } from "./auth";

const encoder = new TextEncoder();

export interface GatewaySignatureInput {
  method: string;
  pathAndQuery: string;
  timestamp: string;
  nonce: string;
  bodyDigest: string;
  installationId: string;
  keyId: string;
  secret: string;
}

export function canonicalGatewayRequest(input: Omit<GatewaySignatureInput, "secret">): string {
  return [
    input.method.toUpperCase(),
    input.pathAndQuery,
    input.timestamp,
    input.nonce,
    input.bodyDigest,
    input.installationId,
    input.keyId,
  ].join("\n");
}

async function importSigningKey(secret: string): Promise<CryptoKey> {
  if (typeof secret !== "string" || encoder.encode(secret).byteLength < 32) {
    throw new Error("Gateway signing key is not configured securely.");
  }
  return crypto.subtle.importKey(
    "raw",
    encoder.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign", "verify"],
  );
}

export async function signGatewayRequest(input: GatewaySignatureInput): Promise<string> {
  const key = await importSigningKey(input.secret);
  const signature = new Uint8Array(await crypto.subtle.sign(
    "HMAC",
    key,
    encoder.encode(canonicalGatewayRequest(input)),
  ));
  return Array.from(signature, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export async function verifyGatewaySignature(
  input: GatewaySignatureInput & { signature: string },
): Promise<boolean> {
  if (!/^[0-9a-f]{64}$/.test(input.signature)) return false;
  const expected = await signGatewayRequest(input);
  return constantTimeEqual(expected, input.signature);
}

function constantTimeEqual(left: string, right: string): boolean {
  if (left.length !== right.length) return false;
  let difference = 0;
  for (let index = 0; index < left.length; index += 1) {
    difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return difference === 0;
}

export async function bodySha256(body: Uint8Array): Promise<string> {
  return sha256Hex(body);
}
