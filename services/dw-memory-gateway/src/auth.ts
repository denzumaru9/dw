export interface InstallationRecord {
  installation_id: string;
  token_sha256: string;
  status: "active" | "revoked";
  expires_at: number | null;
}

export type CredentialResult =
  | { ok: true; installationId: string }
  | { ok: false; status: 401 | 403 | 503; reason: "unauthorized" | "revoked" | "registry_unavailable" };

const encoder = new TextEncoder();

export async function sha256Hex(value: string | Uint8Array): Promise<string> {
  const bytes = typeof value === "string" ? encoder.encode(value) : value;
  const input = new Uint8Array(bytes.byteLength);
  input.set(bytes);
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", input.buffer));
  return Array.from(digest, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

function constantTimeEqual(left: string, right: string): boolean {
  if (left.length !== right.length) return false;
  let difference = 0;
  for (let index = 0; index < left.length; index += 1) {
    difference |= left.charCodeAt(index) ^ right.charCodeAt(index);
  }
  return difference === 0;
}

function parseRegistry(raw: string | undefined): InstallationRecord[] | null {
  if (!raw || raw.length > 262_144) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (
      parsed === null
      || typeof parsed !== "object"
      || Array.isArray(parsed)
      || Object.keys(parsed).length !== 1
      || !Array.isArray((parsed as { installations?: unknown }).installations)
    ) return null;
    const records = (parsed as { installations: unknown[] }).installations;
    if (records.length > 1_000) return null;
    const ids = new Set<string>();
    const hashes = new Set<string>();
    const clean: InstallationRecord[] = [];
    for (const item of records) {
      if (item === null || typeof item !== "object" || Array.isArray(item)) return null;
      const record = item as Record<string, unknown>;
      const keys = Object.keys(record).sort();
      if (
        keys.length !== 4
        || keys.join(",") !== "expires_at,installation_id,status,token_sha256"
        || typeof record.installation_id !== "string"
        || !/^[A-Za-z0-9_-]{1,96}$/.test(record.installation_id)
        || typeof record.token_sha256 !== "string"
        || !/^[0-9a-f]{64}$/.test(record.token_sha256)
        || (record.status !== "active" && record.status !== "revoked")
        || !(record.expires_at === null || (
          typeof record.expires_at === "number"
          && Number.isSafeInteger(record.expires_at)
          && record.expires_at > 0
        ))
        || ids.has(record.installation_id)
        || hashes.has(record.token_sha256)
      ) return null;
      ids.add(record.installation_id);
      hashes.add(record.token_sha256);
      clean.push({
        installation_id: record.installation_id,
        token_sha256: record.token_sha256,
        status: record.status,
        expires_at: record.expires_at,
      });
    }
    return clean;
  } catch {
    return null;
  }
}

export async function verifyInstallationToken(
  authorization: string | null | undefined,
  registryJson: string | undefined,
  nowSeconds = Math.floor(Date.now() / 1_000),
): Promise<CredentialResult> {
  const registry = parseRegistry(registryJson);
  if (!registry) return { ok: false, status: 503, reason: "registry_unavailable" };
  if (typeof authorization !== "string" || !authorization.startsWith("Bearer ")) {
    return { ok: false, status: 401, reason: "unauthorized" };
  }
  const token = authorization.slice(7);
  if (!/^[A-Za-z0-9_-]{32,512}$/.test(token)) {
    return { ok: false, status: 401, reason: "unauthorized" };
  }
  const tokenHash = await sha256Hex(token);
  let matched: InstallationRecord | undefined;
  for (const record of registry) {
    if (constantTimeEqual(record.token_sha256, tokenHash)) matched = record;
  }
  if (!matched) return { ok: false, status: 401, reason: "unauthorized" };
  if (matched.status === "revoked") return { ok: false, status: 403, reason: "revoked" };
  if (matched.expires_at !== null && matched.expires_at <= nowSeconds) {
    return { ok: false, status: 401, reason: "unauthorized" };
  }
  return { ok: true, installationId: matched.installation_id };
}
