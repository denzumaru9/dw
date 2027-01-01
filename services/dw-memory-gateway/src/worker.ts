import { validateEventEnvelope, canonicalJson, ContractError } from "./contracts";
import { sha256Hex } from "./auth";
import { bodySha256, verifyGatewaySignature } from "./signing";
import type { TerminalHubEvent } from "./terminal-hub";
import { createChatPageResponse } from "./chat-page";
export { TerminalHub } from "./terminal-hub";

interface D1Meta { changes: number; last_row_id?: number; }
export interface D1Result<T = Record<string, unknown>> { success: boolean; results?: T[] | null; meta: D1Meta; }
export interface D1Statement {
  bind(...values: unknown[]): D1Statement;
  first<T = Record<string, unknown>>(): Promise<T | null>;
  all<T = Record<string, unknown>>(): Promise<D1Result<T>>;
  run(): Promise<D1Result>;
}
export interface D1Database {
  prepare(sql: string): D1Statement;
  batch<T = Record<string, unknown>>(statements: D1Statement[]): Promise<D1Result<T>[]>;
}
export interface RateLimitBinding {
  limit(input: { key: string; delta?: number }): Promise<{ success: boolean }>;
}
interface TerminalHubStub {
  fetch(request: Request): Promise<Response>;
  notify(event: TerminalHubEvent): Promise<void>;
}
interface TerminalHubBinding {
  idFromName(name: string): unknown;
  get(id: unknown): TerminalHubStub;
}
interface WaitUntilContext {
  waitUntil(promise: Promise<unknown>): void;
}
export interface Env {
  DB: D1Database;
  TERMINAL_HUB?: TerminalHubBinding;
  DW_MEMORY_ENCRYPTION_KEYS?: string;
  DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID?: string;
  RATE_LIMITER?: RateLimitBinding;
}
interface Installation { installation_id: string; owner_id: string; status: string; token_sha256: string; }
interface Identity { installationId: string; ownerId: string; keyId: string; }
interface TerminalMessageRow { id: number; owner_id: string; installation_id: string; session_id: string | null; direction: string; client_message_id: string; body_ciphertext: unknown; body_nonce: unknown; encryption_key_id: string; body_digest: string; created_at: number; status: string; }
export interface Keyring { keys: Map<string, CryptoKey>; activeKeyId: string; }

const MAX_REQUEST_BYTES = 1_048_576;
const MAX_RESPONSE_BYTES = 1_048_576;
const MAX_QUERY_BYTES = 2_048;
const MAX_BATCH_EVENTS = 100;
const MAX_DOWNLOAD_LIMIT = 50;
const KEY_ID = "installation-v1";
const ZERO_DIGEST = "0".repeat(64);
const encoder = new TextEncoder();

function fromDatabaseBlob(value: unknown): Uint8Array {
  const tag = Object.prototype.toString.call(value);
  if (tag === "[object ArrayBuffer]") return new Uint8Array(value as ArrayBuffer);
  if (ArrayBuffer.isView(value)) {
    const view = value as ArrayBufferView;
    return new Uint8Array(view.buffer, view.byteOffset, view.byteLength);
  }
  if (Array.isArray(value) && value.every((byte) => Number.isInteger(byte) && byte >= 0 && byte <= 255)) {
    return Uint8Array.from(value as number[]);
  }
  throw new ApiError(503, "stored_event_integrity_failure");
}

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  const copy = new Uint8Array(new ArrayBuffer(bytes.byteLength));
  copy.set(bytes);
  return copy.buffer;
}

function response(payload: Record<string, unknown>, status: number, requestId: string): Response {
  const body = JSON.stringify(payload);
  if (encoder.encode(body).byteLength > MAX_RESPONSE_BYTES) {
    return new Response(JSON.stringify({ error: "response_too_large" }), {
      status: 502,
      headers: headers(requestId),
    });
  }
  return new Response(body, { status, headers: headers(requestId) });
}
// Exported as a narrow test seam so the 1 MiB response boundary is exercised directly.
export { response as createBoundedResponse };
function headers(requestId: string): Headers {
  return new Headers({
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-request-id": requestId,
  });
}
function error(status: number, code: string, requestId: string): Response {
  return response({ error: code }, status, requestId);
}
export function constantTimeEqual(a: string, b: string): boolean {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i += 1) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
async function readBody(request: Request): Promise<Uint8Array> {
  const length = request.headers.get("content-length");
  if (length !== null) {
    if (!/^\d{1,10}$/.test(length)) throw new ApiError(400, "invalid_content_length");
    if (Number(length) > MAX_REQUEST_BYTES) throw new ApiError(413, "request_too_large");
  }
  if (!request.body) return new Uint8Array();
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const item = await reader.read();
      if (item.done) break;
      total += item.value.byteLength;
      if (total > MAX_REQUEST_BYTES) {
        await reader.cancel();
        throw new ApiError(413, "request_too_large");
      }
      chunks.push(item.value);
    }
  } finally {
    reader.releaseLock();
  }
  const result = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    result.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return result;
}
async function readBoundedResponseText(response: Response, maxBytes: number): Promise<string> {
  const contentLength = response.headers.get("content-length");
  if (contentLength !== null && /^\d{1,10}$/.test(contentLength) && Number(contentLength) > maxBytes) {
    await response.body?.cancel();
    throw new ApiError(502, "research_response_too_large");
  }
  if (!response.body) return "";
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const item = await reader.read();
      if (item.done) break;
      total += item.value.byteLength;
      if (total > maxBytes) {
        await reader.cancel();
        throw new ApiError(502, "research_response_too_large");
      }
      chunks.push(item.value);
    }
  } finally {
    reader.releaseLock();
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder().decode(bytes);
}

class ApiError extends Error {
  constructor(public status: number, public code: string) { super(code); }
}
export async function resolveKeyring(env: Env): Promise<Keyring> {
  const raw = env.DW_MEMORY_ENCRYPTION_KEYS;
  const activeKeyId = env.DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID;
  if (!raw || raw.length > 16384 || !activeKeyId) throw new ApiError(503, "encryption_keyring_unavailable");
  let parsed: unknown;
  try { parsed = JSON.parse(raw); } catch { throw new ApiError(503, "encryption_keyring_invalid"); }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new ApiError(503, "encryption_keyring_invalid");
  const entries = Object.entries(parsed as Record<string, unknown>);
  if (entries.length < 1 || entries.length > 8) throw new ApiError(503, "encryption_keyring_invalid");
  const keys = new Map<string, CryptoKey>();
  for (const [id, value] of entries) {
    if (!/^[A-Za-z0-9._-]{1,32}$/.test(id) || typeof value !== "string") throw new ApiError(503, "encryption_keyring_invalid");
    let bytes: Uint8Array;
    try { const decoded = atob(value); bytes = Uint8Array.from(decoded, (c) => c.charCodeAt(0)); }
    catch { throw new ApiError(503, "encryption_keyring_invalid"); }
    if (bytes.byteLength !== 32 || bytes.every((byte) => byte === 0)) throw new ApiError(503, "encryption_keyring_invalid");
    const key = await crypto.subtle.importKey("raw", toArrayBuffer(bytes), { name: "AES-GCM" }, false, ["encrypt", "decrypt"]);
    keys.set(id, key);
  }
  if (!keys.has(activeKeyId)) throw new ApiError(503, "encryption_keyring_invalid");
  return { keys, activeKeyId };
}
export async function encryptPayload(payload: Record<string, unknown>, aad: Record<string, unknown>, keyring: Keyring) {
  const plaintext = encoder.encode(canonicalJson(payload));
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const key = keyring.keys.get(keyring.activeKeyId);
  if (!key) throw new ApiError(503, "encryption_key_unavailable");
  const ciphertext = new Uint8Array(await crypto.subtle.encrypt(
    { name: "AES-GCM", iv: toArrayBuffer(nonce), additionalData: toArrayBuffer(encoder.encode(canonicalJson(aad))), tagLength: 128 },
    key, toArrayBuffer(plaintext),
  ));
  return {
    ciphertext,
    nonce,
    keyId: keyring.activeKeyId,
    payloadDigest: await sha256Hex(plaintext),
  };
}
export async function decryptPayload(ciphertextValue: unknown, nonceValue: unknown, keyId: string,
  aad: Record<string, unknown>, expectedDigest: string, keyring: Keyring): Promise<Record<string, unknown>> {
  const key = keyring.keys.get(keyId);
  const ciphertext = fromDatabaseBlob(ciphertextValue);
  const nonce = fromDatabaseBlob(nonceValue);
  if (!key || nonce.byteLength !== 12 || !/^[0-9a-f]{64}$/.test(expectedDigest)) {
    throw new ApiError(503, "stored_event_integrity_failure");
  }
  try {
    const plaintext = new Uint8Array(await crypto.subtle.decrypt(
      { name: "AES-GCM", iv: toArrayBuffer(nonce), additionalData: toArrayBuffer(encoder.encode(canonicalJson(aad))), tagLength: 128 },
      key, toArrayBuffer(ciphertext),
    ));
    if (!constantTimeEqual(await sha256Hex(plaintext), expectedDigest)) throw new Error("digest");
    const parsed: unknown = JSON.parse(new TextDecoder().decode(plaintext));
    if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("shape");
    return parsed as Record<string, unknown>;
  } catch { throw new ApiError(503, "stored_event_integrity_failure"); }
}
function aadForEvent(event: Record<string, unknown>, ownerId: string): Record<string, unknown> {
  return {
    event_id: event.event_id,
    installation_id: event.installation_id,
    owner_id: ownerId,
    local_sequence: event.local_sequence,
    event_type: event.event_type,
    schema_version: event.schema_version,
  };
}
export async function serverEventDigest(clientDigest: string, payloadDigest: string, previousDigest: string,
  installationId: string, localSequence: number, eventType: string, schemaVersion: number): Promise<string> {
  return sha256Hex(encoder.encode(canonicalJson({
    client_event_digest: clientDigest,
    payload_digest: payloadDigest,
    previous_event_digest: previousDigest,
    installation_id: installationId,
    local_sequence: localSequence,
    event_type: eventType,
    schema_version: schemaVersion,
  })));
}
async function authenticate(request: Request, body: Uint8Array, env: Env, requestId: string): Promise<Identity> {
  const auth = request.headers.get("authorization");
  const token = auth?.startsWith("Bearer ") ? auth.slice(7) : "";
  const installationId = request.headers.get("x-dw-installation-id") || "";
  const timestamp = request.headers.get("x-dw-gateway-timestamp") || "";
  const nonce = request.headers.get("x-dw-gateway-nonce") || "";
  const bodyDigest = request.headers.get("x-dw-body-sha256") || "";
  const signature = request.headers.get("x-dw-gateway-signature") || "";
  const keyId = request.headers.get("x-dw-gateway-key-id") || "";
  if (!/^[A-Za-z0-9_-]{1,96}$/.test(installationId) || !/^[A-Za-z0-9._~+/=-]{32,4096}$/.test(token)
    || keyId !== KEY_ID || !/^\d{1,12}$/.test(timestamp)
    || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(nonce)
    || !/^[0-9a-f]{64}$/.test(bodyDigest) || !/^[0-9a-f]{64}$/.test(signature)) {
    throw new ApiError(401, "gateway_auth_invalid");
  }
  const issuedAt = Number(timestamp);
  const now = Math.floor(Date.now() / 1000);
  if (!Number.isSafeInteger(issuedAt) || Math.abs(now - issuedAt) > 300) throw new ApiError(401, "gateway_timestamp_stale");
  const actualBodyDigest = await bodySha256(body);
  if (!constantTimeEqual(actualBodyDigest, bodyDigest)) throw new ApiError(401, "gateway_body_digest_mismatch");
  const pathAndQuery = new URL(request.url).pathname + new URL(request.url).search;
  const validSignature = await verifyGatewaySignature({
    method: request.method,
    pathAndQuery,
    timestamp,
    nonce,
    bodyDigest,
    installationId,
    keyId,
    signature,
    secret: token,
  });
  if (!validSignature) throw new ApiError(401, "gateway_signature_invalid");
  const tokenHash = await sha256Hex(token);
  const installation = await env.DB.prepare(
    "SELECT installation_id, owner_id, status, token_sha256 FROM dw_installations WHERE installation_id = ?"
  ).bind(installationId).first<Installation>();
  if (!installation) throw new ApiError(401, "invalid_installation_credentials");
  if (installation.status !== "active") throw new ApiError(403, "installation_revoked");
  if (!constantTimeEqual(installation.token_sha256, tokenHash)) {
    throw new ApiError(401, "invalid_installation_credentials");
  }
  const issuedAtValue = issuedAt;
  const reservation = await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO dw_gateway_nonces (installation_id, nonce, gateway_key_id, issued_at, expires_at) " +
      "SELECT ?, ?, ?, ?, ? WHERE EXISTS (SELECT 1 FROM dw_installations WHERE installation_id = ? AND owner_id = ? AND status = 'active' AND token_sha256 = ?) " +
      "ON CONFLICT(installation_id, nonce) DO NOTHING RETURNING nonce"
    ).bind(installationId, nonce, keyId, issuedAtValue, issuedAtValue + 600, installationId, installation.owner_id, tokenHash),
    env.DB.prepare(
      "DELETE FROM dw_gateway_nonces WHERE rowid IN " +
      "(SELECT rowid FROM dw_gateway_nonces WHERE expires_at < ? ORDER BY expires_at ASC LIMIT 100)"
    ).bind(now),
  ]);
  if (reservation[0]?.results?.length !== 1) throw new ApiError(409, "gateway_nonce_replayed");
  return { installationId, ownerId: installation.owner_id, keyId };
}
function route(url: URL, method: string): "installations" | "enroll" | "revoke" | "upload" | "download" | "state" | "snapshot_save" | "snapshot_load" | "health" | "ready" | "terminal_send" | "terminal_history" | "terminal_sessions_list" | "terminal_session_create" | "terminal_claim" | "terminal_reply" | "terminal_stream" | "terminal_trace_write" | "terminal_trace_history" | "terminal_feedback_write" | "terminal_feedback_summary" | "research_search" | "research_read" | null {
  if (url.pathname === "/v1/health") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "health";
  }
  if (url.pathname === "/v1/ready") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "ready";
  }
  if (url.pathname === "/v1/installations") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "installations";
  }
  if (url.pathname === "/v1/installations/enroll") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "enroll";
  }
  if (url.pathname === "/v1/installations/revoke") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "revoke";
  }
  if (url.pathname === "/v1/memory/events:batch") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "upload";
  }
  if (url.pathname === "/v1/memory/snapshots") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "snapshot_save";
  }
  if (url.pathname === "/v1/memory/snapshots/latest") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "snapshot_load";
  }
  if (url.pathname === "/v1/memory/sync-state") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "state";
  }
  if (url.pathname === "/v1/research/read") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (encoder.encode(url.search).byteLength > MAX_QUERY_BYTES) throw new ApiError(400, "query_too_large");
    const keys = Array.from(url.searchParams.keys());
    const raw = url.searchParams.get("url") || "";
    if (keys.length !== 1 || keys[0] !== "url" || raw.length < 12 || raw.length > 1_800) {
      throw new ApiError(400, "invalid_source_url");
    }
    try { validateResearchSourceUrl(raw); }
    catch { throw new ApiError(400, "invalid_source_url"); }
    return "research_read";
  }
  if (url.pathname === "/v1/research/search") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (encoder.encode(url.search).byteLength > MAX_QUERY_BYTES) throw new ApiError(400, "query_too_large");
    const keys = Array.from(url.searchParams.keys());
    if (keys.length !== 2 || new Set(keys).size !== 2 || !keys.includes("q") || !keys.includes("limit")) {
      throw new ApiError(400, "invalid_query");
    }
    const query = (url.searchParams.get("q") || "").trim();
    const limit = url.searchParams.get("limit") || "";
    if (query.length < 3 || query.length > 160 ||
      Array.from(query).some((character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127)
      || !["1", "2", "3", "4", "5"].includes(limit)) {
      throw new ApiError(400, "invalid_query");
    }
    if (/\b(gun|firearm|ammunition|weapon|knife|vape|nicotine|alcohol|cannabis|marijuana|drug|casino|gambling|betting|porn|suicide|self[- ]harm)\b/i.test(query)) {
      throw new ApiError(403, "research_topic_restricted");
    }
    return "research_search";
  }
  if (url.pathname === "/v1/terminal/sessions") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_sessions_list";
  }
  if (url.pathname === "/v1/terminal/sessions/new") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_session_create";
  }
  if (url.pathname === "/v1/terminal/messages") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_send";
  }
  if (url.pathname === "/v1/terminal/history") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (encoder.encode(url.search).byteLength > MAX_QUERY_BYTES) throw new ApiError(400, "query_too_large");
    const keys = Array.from(url.searchParams.keys());
    const sessionId = url.searchParams.get("session_id");
    if (sessionId !== null && !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(sessionId)) throw new ApiError(400, "invalid_session_id");
    const hasAfter = url.searchParams.has("after");
    const hasBefore = url.searchParams.has("before");
    if (keys.length !== (sessionId === null ? 2 : 3) || new Set(keys).size !== keys.length || hasAfter === hasBefore || !keys.includes("limit")) {
      throw new ApiError(400, "invalid_query");
    }
    const cursor = url.searchParams.get(hasBefore ? "before" : "after") || "";
    const limit = url.searchParams.get("limit") || "";
    const validCursor = /^\d{1,16}$/.test(cursor) && Number.isSafeInteger(Number(cursor))
      && (hasBefore ? Number(cursor) > 0 : Number(cursor) >= 0);
    if (!validCursor || !/^\d{1,3}$/.test(limit) || Number(limit) < 1 || Number(limit) > 50) {
      throw new ApiError(400, "invalid_query");
    }
    return "terminal_history";
  }
  if (url.pathname === "/v1/terminal/runner/claim") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_claim";
  }
  if (url.pathname === "/v1/terminal/feedback") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_feedback_write";
  }
  if (url.pathname === "/v1/terminal/feedback/summary") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_feedback_summary";
  }
  if (url.pathname === "/v1/terminal/runner/traces") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_trace_write";
  }
  if (url.pathname === "/v1/terminal/traces") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (encoder.encode(url.search).byteLength > MAX_QUERY_BYTES) throw new ApiError(400, "query_too_large");
    const keys = Array.from(url.searchParams.keys());
    const after = url.searchParams.get("after") || "";
    const limit = url.searchParams.get("limit") || "";
    const sessionId = url.searchParams.get("session_id");
    if ((keys.length !== 2 && keys.length !== 3) || new Set(keys).size !== keys.length
      || !keys.includes("after") || !keys.includes("limit") || (keys.length === 3 && sessionId === null)
      || (sessionId !== null && (!keys.includes("session_id") || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(sessionId)))
      || !/^\d{1,16}$/.test(after) || !Number.isSafeInteger(Number(after))
      || !/^\d{1,3}$/.test(limit) || Number(limit) < 1 || Number(limit) > 100) {
      throw new ApiError(400, "invalid_query");
    }
    return "terminal_trace_history";
  }
  if (url.pathname === "/v1/terminal/stream") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_stream";
  }
  if (url.pathname === "/v1/terminal/runner/reply") {
    if (method !== "POST") throw new ApiError(405, "method_not_allowed");
    if (url.search) throw new ApiError(400, "unexpected_query");
    return "terminal_reply";
  }
  if (url.pathname === "/v1/memory/events") {
    if (method !== "GET") throw new ApiError(405, "method_not_allowed");
    if (encoder.encode(url.search).byteLength > MAX_QUERY_BYTES) throw new ApiError(400, "query_too_large");
    const keys = Array.from(url.searchParams.keys());
    if (keys.length !== 2 || new Set(keys).size !== 2 || !keys.includes("after") || !keys.includes("limit")) {
      throw new ApiError(400, "invalid_query");
    }
    const after = url.searchParams.get("after") || "";
    const limit = url.searchParams.get("limit") || "";
    if (!/^\d{1,19}$/.test(after) || !/^\d{1,3}$/.test(limit)
      || !Number.isSafeInteger(Number(after)) || Number(after) > 9_223_372_036_854_775_807
      || Number(limit) < 1 || Number(limit) > MAX_DOWNLOAD_LIMIT) throw new ApiError(400, "invalid_query");
    return "download";
  }
  return null;
}
async function listInstallations(identity: Identity, env: Env, requestId: string): Promise<Response> {
  const rows = await env.DB.prepare(
    "SELECT installation_id,status,created_at,last_seen_at,revoked_at FROM dw_installations " +
    "WHERE owner_id=? ORDER BY CASE WHEN status='active' THEN 0 ELSE 1 END,created_at DESC LIMIT 16"
  ).bind(identity.ownerId).all<{
    installation_id: string; status: string; created_at: number | null;
    last_seen_at: number | null; revoked_at: number | null;
  }>();
  const installations = (rows.results || []).map((row) => ({
    installation_id: row.installation_id, status: row.status,
    created_at: row.created_at == null ? null : Number(row.created_at),
    last_seen_at: row.last_seen_at == null ? null : Number(row.last_seen_at),
    revoked_at: row.revoked_at == null ? null : Number(row.revoked_at),
    is_current: row.installation_id === identity.installationId,
  }));
  return response({ installations, active_count: installations.filter((item) => item.status === "active").length,
    maximum_active: 8 }, 200, requestId);
}

async function revokeInstallation(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  let parsed: unknown;
  try { parsed = JSON.parse(new TextDecoder().decode(body)); }
  catch { throw new ApiError(400, "invalid_revocation_request"); }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new ApiError(400, "invalid_revocation_request");
  const input = parsed as Record<string, unknown>;
  if (Object.keys(input).length !== 1 || typeof input.installation_id !== "string" ||
      !/^dw-android-[0-9a-f-]{36}$/.test(input.installation_id)) throw new ApiError(400, "invalid_revocation_request");
  if (input.installation_id === identity.installationId) throw new ApiError(409, "cannot_revoke_current_installation");
  const writes = await env.DB.batch([
    env.DB.prepare("UPDATE dw_installations SET status='revoked',revoked_at=unixepoch() WHERE installation_id=? AND owner_id=? AND status='active'")
      .bind(input.installation_id, identity.ownerId),
    env.DB.prepare(
      "INSERT INTO dw_security_audit (installation_id,action,outcome,http_status,request_id,gateway_key_id) " +
      "SELECT ?,'installation_revoke','success',200,?,'installation-v1' " +
      "WHERE EXISTS (SELECT 1 FROM dw_installations WHERE installation_id=? AND owner_id=? AND status='revoked')"
    ).bind(input.installation_id, requestId, input.installation_id, identity.ownerId),
  ]);
  if (writes[0]?.meta.changes !== 1 || writes[1]?.meta.changes !== 1) throw new ApiError(404, "installation_not_found_or_inactive");
  return response({ installation_id: input.installation_id, status: "revoked" }, 200, requestId);
}

async function enrollInstallation(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  let parsed: unknown;
  try { parsed = JSON.parse(new TextDecoder().decode(body)); }
  catch { throw new ApiError(400, "invalid_enrollment_request"); }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new ApiError(400, "invalid_enrollment_request");
  const input = parsed as Record<string, unknown>;
  if (Object.keys(input).length !== 1 || input.purpose !== "android_memory_sync_v1") throw new ApiError(400, "invalid_enrollment_request");
  const installationId = "dw-android-" + crypto.randomUUID();
  const random = crypto.getRandomValues(new Uint8Array(32));
  let binary = "";
  for (const byte of random) binary += String.fromCharCode(byte);
  const token = btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  const tokenHash = await sha256Hex(token);
  const writes = await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO dw_installations (installation_id,owner_id,token_sha256,status) " +
      "SELECT ?, ?, ?, 'active' WHERE EXISTS (" +
      "SELECT 1 FROM dw_installations WHERE installation_id=? AND owner_id=? AND status='active') " +
      "AND (SELECT COUNT(*) FROM dw_installations WHERE owner_id=? AND status='active') < 8"
    ).bind(installationId, identity.ownerId, tokenHash, identity.installationId, identity.ownerId, identity.ownerId),
    env.DB.prepare(
      "INSERT INTO dw_security_audit (installation_id,action,outcome,http_status,request_id,gateway_key_id) " +
      "SELECT ?,'installation_enroll','success',201,?,'installation-v1' " +
      "WHERE EXISTS (SELECT 1 FROM dw_installations WHERE installation_id=? AND owner_id=? AND token_sha256=?)"
    ).bind(installationId, requestId, installationId, identity.ownerId, tokenHash),
  ]);
  if (writes[0]?.meta.changes !== 1 || writes[1]?.meta.changes !== 1) throw new ApiError(409, "installation_enrollment_limit_or_state");
  return response({ installation_id: installationId, installation_token: token, key_id: "installation-v1", credential_delivery: "one_time" }, 201, requestId);
}

async function upload(request: Request, body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  let parsed: unknown;
  try { parsed = JSON.parse(new TextDecoder().decode(body)); }
  catch { return error(400, "invalid_json", requestId); }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)
    || Object.keys(parsed).length !== 1 || !Array.isArray((parsed as { events?: unknown }).events)) {
    return error(400, "invalid_event_batch", requestId);
  }
  const events = (parsed as { events: unknown[] }).events;
  if (events.length < 1 || events.length > MAX_BATCH_EVENTS) return error(400, "invalid_event_batch", requestId);
  const ids = new Set<string>();
  for (const event of events) {
    try { await validateEventEnvelope(event); }
    catch (e) { if (e instanceof ContractError) return error(400, "invalid_event_envelope", requestId); throw e; }
    const row = event as Record<string, unknown>;
    if (row.installation_id !== identity.installationId) return error(403, "installation_scope_mismatch", requestId);
    if (ids.has(String(row.event_id))) return error(400, "duplicate_event_id_in_batch", requestId);
    ids.add(String(row.event_id));
  }
  const keyring = await resolveKeyring(env);
  const placeholders = events.map(() => "?").join(",");
  const existingRows = await env.DB.prepare(
    "SELECT server_sequence, event_id, owner_id, installation_id, client_event_digest FROM dw_memory_events WHERE event_id IN (" + placeholders + ")"
  ).bind(...events.map((e) => (e as Record<string, unknown>).event_id)).all<{
    server_sequence: number; event_id: string; owner_id: string; installation_id: string; client_event_digest: string;
  }>();
  const cutoffRow = await env.DB.prepare(
    "SELECT COALESCE(MAX(through_server_sequence), 0) AS cutoff FROM dw_memory_tombstones WHERE owner_id = ?"
  ).bind(identity.ownerId).first<{ cutoff: number }>();
  const cutoff = Number(cutoffRow?.cutoff || 0);
  const accepted: Record<string, unknown>[] = [];
  const newEvents: Record<string, unknown>[] = [];
  for (const event of events as Record<string, unknown>[]) {
    const existing = existingRows.results?.find((row) => row.event_id === event.event_id);
    if (!existing) { newEvents.push(event); continue; }
    if (Number(existing.server_sequence) <= cutoff) return error(410, "event_covered_by_tombstone", requestId);
    if (existing.owner_id !== identity.ownerId || existing.installation_id !== identity.installationId
      || !constantTimeEqual(existing.client_event_digest, String(event.digest))) {
      return error(409, "event_id_conflict", requestId);
    }
    accepted.push({ event_id: event.event_id, server_sequence: Number(existing.server_sequence), duplicate: true });
  }
  const cursorRow = await env.DB.prepare(
    "SELECT last_accepted_local_sequence FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ?"
  ).bind(identity.installationId, identity.ownerId).first<{ last_accepted_local_sequence: number }>();
  const oldSequence = Number(cursorRow?.last_accepted_local_sequence || 0);
  let nextSequence = oldSequence;
  const previousRow = await env.DB.prepare(
    "SELECT local_sequence, event_digest FROM dw_memory_events WHERE installation_id = ? ORDER BY local_sequence DESC LIMIT 1"
  ).bind(identity.installationId).first<{ local_sequence: number; event_digest: string }>();
  const latestLocalSequence = Number(previousRow?.local_sequence || 0);
  if (latestLocalSequence !== oldSequence) return error(503, "sync_cursor_integrity_failure", requestId);
  let previousDigest = previousRow?.event_digest || ZERO_DIGEST;
  const prepared: { event: Record<string, unknown>; encrypted: Awaited<ReturnType<typeof encryptPayload>>; previous: string; digest: string }[] = [];
  for (const event of newEvents) {
    const localSequence = Number(event.local_sequence);
    if (localSequence !== nextSequence + 1) return error(409, "local_sequence_conflict", requestId);
    nextSequence = localSequence;
    const aad = aadForEvent(event, identity.ownerId);
    const encrypted = await encryptPayload(event.payload as Record<string, unknown>, aad, keyring);
    const digest = await serverEventDigest(String(event.digest), encrypted.payloadDigest, previousDigest,
      identity.installationId, localSequence, String(event.event_type), Number(event.schema_version));
    prepared.push({ event, encrypted, previous: previousDigest, digest });
    previousDigest = digest;
  }
  if (prepared.length) {
    const statements: D1Statement[] = [
      env.DB.prepare(
        "INSERT INTO dw_sync_cursors (installation_id, owner_id) VALUES (?, ?) ON CONFLICT(installation_id) DO NOTHING"
      ).bind(identity.installationId, identity.ownerId),
      env.DB.prepare(
        "UPDATE dw_sync_cursors SET last_accepted_local_sequence = ?, updated_at = unixepoch() " +
        "WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = ? " +
        "RETURNING last_accepted_local_sequence"
      ).bind(nextSequence, identity.installationId, identity.ownerId, oldSequence),
    ];
    for (const item of prepared) {
      const e = item.event;
      statements.push(env.DB.prepare(
        "INSERT INTO dw_memory_events (event_id, owner_id, installation_id, local_sequence, event_type, schema_version, " +
        "payload_ciphertext, payload_nonce, encryption_key_id, payload_digest, client_event_digest, previous_event_digest, event_digest) " +
        "SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ? " +
        "WHERE changes() = 1 AND EXISTS (SELECT 1 FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = ?) " +
        "AND EXISTS (SELECT 1 FROM dw_installations WHERE installation_id = ? AND owner_id = ? AND status = 'active') " +
        "RETURNING server_sequence"
      ).bind(
        e.event_id, identity.ownerId, identity.installationId, e.local_sequence, e.event_type, e.schema_version,
        item.encrypted.ciphertext, item.encrypted.nonce, item.encrypted.keyId, item.encrypted.payloadDigest,
        e.digest, item.previous, item.digest, identity.installationId, identity.ownerId, nextSequence,
        identity.installationId, identity.ownerId,
      ));
    }
    statements.push(env.DB.prepare(
      "INSERT INTO dw_security_audit (installation_id, action, outcome, http_status, request_id, gateway_key_id) " +
      "SELECT ?, 'memory_event_batch', 'accepted', 200, ?, ? WHERE changes() = 1 AND EXISTS " +
      "(SELECT 1 FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ? AND last_accepted_local_sequence = ?)"
    ).bind(identity.installationId, requestId, identity.keyId, identity.installationId, identity.ownerId, nextSequence));
    statements.push(env.DB.prepare(
      "UPDATE dw_installations SET last_seen_at = unixepoch() WHERE installation_id = ? AND owner_id = ? AND status = 'active' AND changes() = 1"
    ).bind(identity.installationId, identity.ownerId));
    let batchResults: D1Result[] | null = null;
    try {
      batchResults = await env.DB.batch(statements);
    } catch {
      batchResults = null;
    }
    if (!batchResults || !batchResults[1]?.results?.length) {
      try {
        const raced = await env.DB.prepare(
          "SELECT server_sequence, event_id, owner_id, installation_id, local_sequence, client_event_digest " +
          "FROM dw_memory_events WHERE event_id IN (" + prepared.map(() => "?").join(",") + ")"
        ).bind(...prepared.map((item) => item.event.event_id)).all<{
          server_sequence: number; event_id: string; owner_id: string; installation_id: string;
          local_sequence: number; client_event_digest: string;
        }>();
        const racedRows = raced.results || [];
        const allCommitted = racedRows.length === prepared.length && prepared.every((item) => {
          const row = racedRows.find((candidate) => candidate.event_id === item.event.event_id);
          return !!row && row.owner_id === identity.ownerId
            && row.installation_id === identity.installationId
            && Number(row.local_sequence) === Number(item.event.local_sequence)
            && Number(row.server_sequence) > cutoff
            && constantTimeEqual(row.client_event_digest, String(item.event.digest));
        });
        if (allCommitted) {
          const currentCursor = await env.DB.prepare(
            "SELECT last_accepted_local_sequence FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ?"
          ).bind(identity.installationId, identity.ownerId).first<{ last_accepted_local_sequence: number }>();
          for (const item of prepared) {
            const row = racedRows.find((candidate) => candidate.event_id === item.event.event_id);
            if (row) accepted.push({
              event_id: item.event.event_id,
              server_sequence: Number(row.server_sequence),
              duplicate: true,
            });
          }
          return response({
            accepted,
            last_accepted_local_sequence: Number(currentCursor?.last_accepted_local_sequence || 0),
          }, 200, requestId);
        }
      } catch {
        return error(503, "memory_service_unavailable", requestId);
      }
      return error(409, "event_conflict", requestId);
    }
    for (let i = 0; i < prepared.length; i += 1) {
      const result = batchResults[i + 2];
      const sequence = result?.results?.[0]?.server_sequence;
      if (typeof sequence !== "number") return error(503, "memory_service_unavailable", requestId);
      accepted.push({ event_id: prepared[i].event.event_id, server_sequence: sequence, duplicate: false });
    }
  }
  return response({ accepted, last_accepted_local_sequence: Math.max(oldSequence, nextSequence) }, 200, requestId);
}
async function download(url: URL, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const after = Number(url.searchParams.get("after"));
  const limit = Number(url.searchParams.get("limit"));
  const keyring = await resolveKeyring(env);
  const [cutoffRow, page] = await env.DB.batch([
    env.DB.prepare("SELECT COALESCE(MAX(through_server_sequence), 0) AS cutoff FROM dw_memory_tombstones WHERE owner_id = ?")
      .bind(identity.ownerId),
    env.DB.prepare(
      "SELECT e.server_sequence, e.event_id, e.owner_id, e.installation_id, e.local_sequence, e.event_type, e.schema_version, " +
      "e.payload_ciphertext, e.payload_nonce, e.encryption_key_id, e.payload_digest, e.client_event_digest, " +
      "e.previous_event_digest, e.event_digest, prev.event_digest AS predecessor_event_digest " +
      "FROM dw_memory_events e LEFT JOIN dw_memory_events prev " +
      "ON prev.installation_id = e.installation_id AND prev.local_sequence = e.local_sequence - 1 " +
      "WHERE e.owner_id = ? AND e.server_sequence > " +
      "(SELECT COALESCE(MAX(through_server_sequence), 0) FROM dw_memory_tombstones WHERE owner_id = ?) " +
      "AND e.server_sequence > ? ORDER BY e.server_sequence ASC LIMIT ?"
    ).bind(identity.ownerId, identity.ownerId, after, limit + 1),
  ]);
  const cutoff = Number(cutoffRow?.results?.[0]?.cutoff || 0);
  const rows = (page?.results || []) as Record<string, unknown>[];
  const pageRows = rows.slice(0, limit);
  const result: Record<string, unknown>[] = [];
  for (const row of pageRows) {
    const localSequence = Number(row.local_sequence);
    let expectedPrevious = ZERO_DIGEST;
    if (localSequence > 1) {
      if (typeof row.predecessor_event_digest !== "string") return error(503, "stored_event_chain_gap", requestId);
      expectedPrevious = row.predecessor_event_digest;
    }
    if (!constantTimeEqual(String(row.previous_event_digest), expectedPrevious)) {
      return error(503, "stored_event_chain_mismatch", requestId);
    }
    const expectedDigest = await serverEventDigest(
      String(row.client_event_digest), String(row.payload_digest), String(row.previous_event_digest),
      String(row.installation_id), localSequence, String(row.event_type), Number(row.schema_version),
    );
    if (!constantTimeEqual(String(row.event_digest), expectedDigest)) return error(503, "stored_event_digest_mismatch", requestId);
    const aad = {
      event_id: row.event_id, installation_id: row.installation_id, owner_id: row.owner_id,
      local_sequence: localSequence, event_type: row.event_type, schema_version: Number(row.schema_version),
    };
    let payload: Record<string, unknown>;
    try {
      payload = await decryptPayload(
        row.payload_ciphertext as Uint8Array, row.payload_nonce as Uint8Array,
        String(row.encryption_key_id), aad, String(row.payload_digest), keyring,
      );
    } catch { return error(503, "stored_event_integrity_failure", requestId); }
    const envelope = {
      schema_version: Number(row.schema_version),
      event_id: String(row.event_id),
      installation_id: String(row.installation_id),
      local_sequence: localSequence,
      event_type: String(row.event_type),
      payload,
      digest: String(row.client_event_digest),
    };
    try { await validateEventEnvelope(envelope); }
    catch { return error(503, "stored_event_contract_failure", requestId); }
    result.push({
      server_sequence: Number(row.server_sequence),
      envelope,
      previous_event_digest: String(row.previous_event_digest),
      event_digest: String(row.event_digest),
    });
  }
  const finalCutoff = await env.DB.prepare(
    "SELECT COALESCE(MAX(through_server_sequence), 0) AS cutoff FROM dw_memory_tombstones WHERE owner_id = ?"
  ).bind(identity.ownerId).first<{ cutoff: number }>();
  if (Number(finalCutoff?.cutoff || 0) !== cutoff) return error(409, "tombstone_cutoff_changed", requestId);
  const pageCursor = pageRows.length ? Number(pageRows[pageRows.length - 1].server_sequence) : Math.max(after, cutoff);
  const cursorRow = await env.DB.prepare(
    "SELECT last_delivered_server_sequence FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ?"
  ).bind(identity.installationId, identity.ownerId).first<{ last_delivered_server_sequence: number }>();
  const highWater = Math.max(Number(cursorRow?.last_delivered_server_sequence || 0), pageCursor);
  await env.DB.batch([
    env.DB.prepare(
      "INSERT INTO dw_sync_cursors (installation_id, owner_id, last_delivered_server_sequence) VALUES (?, ?, ?) " +
      "ON CONFLICT(installation_id) DO UPDATE SET last_delivered_server_sequence = " +
      "MAX(dw_sync_cursors.last_delivered_server_sequence, excluded.last_delivered_server_sequence), updated_at = unixepoch()"
    ).bind(identity.installationId, identity.ownerId, highWater),
  ]);
  return response({
    events: result,
    next_cursor: pageCursor,
    tombstone_through_server_sequence: cutoff,
    has_more: rows.length > limit,
  }, 200, requestId);
}
async function validateTaskLedgerSnapshotPayload(value: unknown): Promise<Record<string, unknown>> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) throw new ApiError(400, "invalid_snapshot_payload");
  const payload = value as Record<string, unknown>;
  if (Object.keys(payload).length !== 2 || payload.schema_version !== 1
      || !Array.isArray(payload.tasks) || payload.tasks.length > 500) throw new ApiError(400, "invalid_snapshot_payload");
  const size = encoder.encode(canonicalJson(payload)).byteLength;
  if (size < 2 || size > MAX_REQUEST_BYTES - 4096) throw new ApiError(413, "snapshot_payload_too_large");
  return payload;
}
async function saveTaskLedgerSnapshot(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  let parsed: unknown;
  try { parsed = JSON.parse(new TextDecoder().decode(body)); }
  catch { throw new ApiError(400, "invalid_snapshot_request"); }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) throw new ApiError(400, "invalid_snapshot_request");
  const request = parsed as Record<string, unknown>;
  if (Object.keys(request).length !== 2 || !Object.hasOwn(request, "expected_version") || !Object.hasOwn(request, "payload")) {
    throw new ApiError(400, "invalid_snapshot_request");
  }
  const expected = request.expected_version;
  if (typeof expected !== "number" || !Number.isSafeInteger(expected) || expected < 0) throw new ApiError(400, "invalid_snapshot_version");
  const payload = await validateTaskLedgerSnapshotPayload(request.payload);
  const [head, cursor, cutoffRow] = await env.DB.batch([
    env.DB.prepare(
      "SELECT h.snapshot_id,h.snapshot_version,h.covered_server_sequence,s.payload_digest,s.tombstone_through_server_sequence " +
      "FROM dw_snapshot_heads h JOIN dw_memory_snapshots s ON s.snapshot_id=h.snapshot_id " +
      "WHERE h.installation_id=? AND h.owner_id=?"
    ).bind(identity.installationId, identity.ownerId),
    env.DB.prepare("SELECT COALESCE(MAX(server_sequence),0) AS latest FROM dw_memory_events WHERE owner_id=?").bind(identity.ownerId),
    env.DB.prepare("SELECT COALESCE(MAX(through_server_sequence),0) AS cutoff FROM dw_memory_tombstones WHERE owner_id=?").bind(identity.ownerId),
  ]);
  const current = head?.results?.[0] as Record<string, unknown> | undefined;
  const version = Number(current?.snapshot_version || 0);
  if (expected !== version) throw new ApiError(409, "snapshot_version_conflict");
  const covered = Number(cursor?.results?.[0]?.latest || 0);
  const tombstone = Number(cutoffRow?.results?.[0]?.cutoff || 0);
  if (tombstone > 0 && covered <= tombstone) throw new ApiError(409, "snapshot_covered_by_tombstone");
  const snapshotId = crypto.randomUUID();
  const nextVersion = version + 1;
  const aad = {
    snapshot_id: snapshotId, installation_id: identity.installationId, owner_id: identity.ownerId,
    schema_version: 1, covered_server_sequence: covered, snapshot_version: nextVersion,
    tombstone_through_server_sequence: tombstone,
  };
  const encrypted = await encryptPayload(payload, aad, await resolveKeyring(env));
  if (current && Number(current.covered_server_sequence) === covered
      && Number(current.tombstone_through_server_sequence) === tombstone
      && current.payload_digest === encrypted.payloadDigest) {
    return response({ snapshot_version: version, created: false }, 200, requestId);
  }
  const previous = typeof current?.snapshot_id === "string" ? current.snapshot_id : null;
  try {
    await env.DB.batch([
      env.DB.prepare(
        "INSERT INTO dw_memory_snapshots (snapshot_id,owner_id,installation_id,schema_version,covered_server_sequence," +
        "payload_ciphertext,payload_nonce,encryption_key_id,payload_digest,snapshot_version,previous_snapshot_id,tombstone_through_server_sequence) " +
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)"
      ).bind(snapshotId, identity.ownerId, identity.installationId, 1, covered, encrypted.ciphertext,
        encrypted.nonce, encrypted.keyId, encrypted.payloadDigest, nextVersion, previous, tombstone),
      env.DB.prepare(
        "INSERT INTO dw_snapshot_heads (installation_id,owner_id,snapshot_id,snapshot_version,covered_server_sequence,updated_at) " +
        "VALUES (?,?,?,?,?,unixepoch()) ON CONFLICT(installation_id) DO UPDATE SET owner_id=excluded.owner_id," +
        "snapshot_id=excluded.snapshot_id,snapshot_version=excluded.snapshot_version," +
        "covered_server_sequence=excluded.covered_server_sequence,updated_at=unixepoch() " +
        "WHERE dw_snapshot_heads.owner_id=excluded.owner_id"
      ).bind(identity.installationId, identity.ownerId, snapshotId, nextVersion, covered),
    ]);
  } catch (error) {
    const message = error instanceof Error ? error.message : "";
    if (message.includes("snapshot_version_conflict") || message.includes("snapshot_head_conflict")) {
      throw new ApiError(409, "snapshot_version_conflict");
    }
    throw new ApiError(503, "snapshot_store_unavailable");
  }
  return response({ snapshot_version: nextVersion, created: true }, 201, requestId);
}
async function loadTaskLedgerSnapshot(identity: Identity, env: Env, requestId: string): Promise<Response> {
  const row = await env.DB.prepare(
    "SELECT s.snapshot_id,s.schema_version,s.covered_server_sequence,s.payload_ciphertext,s.payload_nonce," +
    "s.encryption_key_id,s.payload_digest,s.snapshot_version,s.tombstone_through_server_sequence " +
    "FROM dw_snapshot_heads h JOIN dw_memory_snapshots s ON s.snapshot_id=h.snapshot_id " +
    "WHERE h.installation_id=? AND h.owner_id=?"
  ).bind(identity.installationId, identity.ownerId).first<Record<string, unknown>>();
  if (!row) throw new ApiError(404, "snapshot_not_found");
  const cutoffRow = await env.DB.prepare(
    "SELECT COALESCE(MAX(through_server_sequence),0) AS cutoff FROM dw_memory_tombstones WHERE owner_id=?"
  ).bind(identity.ownerId).first<{ cutoff: number }>();
  const cutoff = Number(cutoffRow?.cutoff || 0);
  if (Number(row.tombstone_through_server_sequence) !== cutoff
      || (cutoff > 0 && Number(row.covered_server_sequence) <= cutoff)) throw new ApiError(410, "snapshot_invalidated");
  const aad = {
    snapshot_id: String(row.snapshot_id), installation_id: identity.installationId, owner_id: identity.ownerId,
    schema_version: Number(row.schema_version), covered_server_sequence: Number(row.covered_server_sequence),
    snapshot_version: Number(row.snapshot_version), tombstone_through_server_sequence: cutoff,
  };
  const payload = await decryptPayload(row.payload_ciphertext, row.payload_nonce, String(row.encryption_key_id),
    aad, String(row.payload_digest), await resolveKeyring(env));
  await validateTaskLedgerSnapshotPayload(payload);
  return response({ snapshot_version: Number(row.snapshot_version), covered_server_sequence: Number(row.covered_server_sequence), payload }, 200, requestId);
}
async function syncState(identity: Identity, env: Env, requestId: string): Promise<Response> {
  const [cursor, cutoff] = await env.DB.batch([
    env.DB.prepare(
      "SELECT last_accepted_local_sequence, last_delivered_server_sequence FROM dw_sync_cursors WHERE installation_id = ? AND owner_id = ?"
    ).bind(identity.installationId, identity.ownerId),
    env.DB.prepare(
      "SELECT COALESCE(MAX(through_server_sequence), 0) AS cutoff FROM dw_memory_tombstones WHERE owner_id = ?"
    ).bind(identity.ownerId),
  ]);
  const row = cursor?.results?.[0] as Record<string, unknown> | undefined;
  return response({
    schema_version: 1,
    last_accepted_local_sequence: Number(row?.last_accepted_local_sequence || 0),
    last_delivered_server_sequence: Number(row?.last_delivered_server_sequence || 0),
    tombstone_through_server_sequence: Number(cutoff?.results?.[0]?.cutoff || 0),
  }, 200, requestId);
}

// Terminal messages are encrypted with owner/install/direction/message-bound AES-GCM AAD. The mailbox is independent of memory-event sync.
async function terminalStream(request: Request, identity: Identity, env: Env): Promise<Response> {
  if (!env.TERMINAL_HUB) throw new ApiError(503, "terminal_stream_unavailable");
  const id = env.TERMINAL_HUB.idFromName(identity.ownerId);
  const stub = env.TERMINAL_HUB.get(id);
  const headers = new Headers(request.headers);
  headers.delete("authorization");
  headers.delete("x-dw-installation-id");
  headers.delete("x-dw-gateway-timestamp");
  headers.delete("x-dw-gateway-nonce");
  headers.delete("x-dw-body-sha256");
  headers.delete("x-dw-gateway-key-id");
  headers.delete("x-dw-gateway-signature");
  return stub.fetch(new Request(request, { headers }));
}

function notifyTerminal(
  env: Env,
  ownerId: string,
  event: TerminalHubEvent,
  executionCtx?: WaitUntilContext,
): void {
  if (!env.TERMINAL_HUB) return;
  const id = env.TERMINAL_HUB.idFromName(ownerId);
  const delivery = env.TERMINAL_HUB.get(id).notify(event).catch(() => undefined);
  if (executionCtx) executionCtx.waitUntil(delivery);
  else void delivery;
}

async function parseTerminalBody(body: Uint8Array): Promise<Record<string, unknown>> {
  if (body.byteLength < 2 || body.byteLength > 8192) throw new ApiError(400, "invalid_terminal_body");
  let value: unknown;
  try { value = JSON.parse(new TextDecoder().decode(body)); } catch { throw new ApiError(400, "invalid_terminal_body"); }
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new ApiError(400, "invalid_terminal_body");
  return value as Record<string, unknown>;
}
function terminalText(value: unknown): string {
  if (typeof value !== "string" || value.trim().length < 1 || value.length > 4000) throw new ApiError(400, "invalid_terminal_text");
  return value.trim();
}
function terminalAad(ownerId: string, installationId: string, direction: string, messageId: string): Record<string, unknown> {
  return { owner_id: ownerId, installation_id: installationId, direction, client_message_id: messageId, purpose: "dw-terminal-message-v1" };
}
async function terminalSessionsList(identity: Identity, env: Env, requestId: string): Promise<Response> {
  const result = await env.DB.prepare(
    "SELECT s.session_id,s.title,s.created_at,s.updated_at FROM dw_terminal_sessions s " +
    "WHERE s.owner_id=? AND s.installation_id=? AND s.status='active' " +
    "AND EXISTS (SELECT 1 FROM dw_terminal_messages m WHERE m.session_id=s.session_id AND m.owner_id=s.owner_id AND m.installation_id=s.installation_id) " +
    "ORDER BY s.updated_at DESC LIMIT 100"
  ).bind(identity.ownerId, identity.installationId).all<{session_id:string;title:string;created_at:number;updated_at:number}>();
  return response({ sessions: result.results || [] }, 200, requestId);
}
async function terminalSessionCreate(body: Uint8Array, _identity: Identity, _env: Env, requestId: string): Promise<Response> {
  const data = await parseTerminalBody(body);
  if (Object.keys(data).length !== 0) throw new ApiError(400, "invalid_session_request");
  // Return an ephemeral ID only. The database row is created with the first accepted message.
  const sessionId = crypto.randomUUID();
  const now = Math.floor(Date.now()/1000);
  return response({ session: { session_id: sessionId, title: "Percakapan baru", created_at: now, updated_at: now } }, 201, requestId);
}
async function terminalSend(body: Uint8Array, identity: Identity, env: Env, requestId: string, executionCtx?: WaitUntilContext): Promise<Response> {
  const data = await parseTerminalBody(body);
  const messageId = data.message_id;
  let sessionId = data.session_id;
  const text = terminalText(data.text);
  if (typeof messageId !== "string" || !/^[A-Za-z0-9._:-]{1,80}$/.test(messageId)) throw new ApiError(400, "invalid_message_id");

  let createSession = false;
  let sessionTitle = "Percakapan baru";
  if (sessionId === undefined) {
    // Older Android clients omit session_id. Create their legacy session only with the first valid message.
    const legacy = await env.DB.prepare("SELECT session_id FROM dw_terminal_sessions WHERE owner_id=? AND installation_id=? AND status='active' AND title='Terminal Android' ORDER BY created_at ASC LIMIT 1")
      .bind(identity.ownerId, identity.installationId).first<{session_id:string}>();
    sessionId = legacy?.session_id || crypto.randomUUID();
    if (!legacy) {
      createSession = true;
      sessionTitle = "Terminal Android";
    }
  }
  if (typeof sessionId !== "string" || !/^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(sessionId)) {
    throw new ApiError(400, "invalid_session_id");
  }

  const ownedSession = await env.DB.prepare(
    "SELECT session_id FROM dw_terminal_sessions WHERE session_id=? AND owner_id=? AND installation_id=? AND status='active'"
  ).bind(sessionId, identity.ownerId, identity.installationId).first<{session_id:string}>();
  if (!ownedSession) {
    const collision = await env.DB.prepare("SELECT session_id FROM dw_terminal_sessions WHERE session_id=?")
      .bind(sessionId).first<{session_id:string}>();
    if (collision) throw new ApiError(404, "terminal_session_not_found");
    createSession = true;
  }

  const aad = terminalAad(identity.ownerId, identity.installationId, "owner_to_dw", messageId);
  const encrypted = await encryptPayload({ text }, aad, await resolveKeyring(env));
  const insertMessage = env.DB.prepare(
    "INSERT OR IGNORE INTO dw_terminal_messages (owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,status) VALUES (?,?,?,'owner_to_dw',?,?,?,?,?,'pending')"
  ).bind(identity.ownerId, identity.installationId, sessionId, messageId, encrypted.ciphertext, encrypted.nonce, encrypted.keyId, encrypted.payloadDigest);

  let insertedChanges = 0;
  if (createSession) {
    const results = await env.DB.batch([
      env.DB.prepare("INSERT OR IGNORE INTO dw_terminal_sessions (session_id,owner_id,installation_id,title,status) VALUES (?,?,?,?, 'active')")
        .bind(sessionId, identity.ownerId, identity.installationId, sessionTitle),
      insertMessage,
    ]);
    insertedChanges = results[1]?.meta.changes || 0;
  } else {
    const inserted = await insertMessage.run();
    insertedChanges = inserted.meta.changes;
  }

  const row = await env.DB.prepare(
    "SELECT id,owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,created_at,status FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND direction='owner_to_dw' AND client_message_id=?"
  ).bind(identity.ownerId, identity.installationId, messageId).first<TerminalMessageRow>();
  if (!row) {
    if (createSession) {
      await env.DB.prepare("DELETE FROM dw_terminal_sessions WHERE session_id=? AND owner_id=? AND installation_id=? AND NOT EXISTS (SELECT 1 FROM dw_terminal_messages WHERE session_id=?)")
        .bind(sessionId, identity.ownerId, identity.installationId, sessionId).run();
    }
    throw new ApiError(503, "terminal_message_unavailable");
  }
  if (row.session_id !== sessionId) {
    if (createSession) {
      await env.DB.prepare("DELETE FROM dw_terminal_sessions WHERE session_id=? AND owner_id=? AND installation_id=? AND NOT EXISTS (SELECT 1 FROM dw_terminal_messages WHERE session_id=?)")
        .bind(sessionId, identity.ownerId, identity.installationId, sessionId).run();
    }
    throw new ApiError(409, "message_id_conflict");
  }
  const decrypted = await decryptPayload(row.body_ciphertext, row.body_nonce, row.encryption_key_id,
    aad, row.body_digest, await resolveKeyring(env));
  if (decrypted.text !== text) throw new ApiError(409, "message_id_conflict");
  await env.DB.prepare("UPDATE dw_terminal_sessions SET updated_at=unixepoch(),title=CASE WHEN title='Percakapan baru' THEN substr(?,1,96) ELSE title END WHERE session_id=? AND owner_id=?").bind(text,sessionId,identity.ownerId).run();
  notifyTerminal(env, identity.ownerId, {
    type: "message_available",
    cursor: row.id,
    dispatchRunner: insertedChanges > 0,
  }, executionCtx);
  return response({ message: { id: row.id, session_id: sessionId, direction: row.direction, client_message_id: row.client_message_id, text, created_at: row.created_at, status: row.status } }, 202, requestId);
}
async function terminalHistory(url: URL, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const beforeMode = url.searchParams.has("before");
  const cursor = Number(url.searchParams.get(beforeMode ? "before" : "after"));
  const limit = Number(url.searchParams.get("limit"));
  const sessionId = url.searchParams.get("session_id");
  if (sessionId !== null) {
    const owned = await env.DB.prepare("SELECT session_id FROM dw_terminal_sessions WHERE session_id=? AND owner_id=? AND installation_id=?").bind(sessionId,identity.ownerId,identity.installationId).first<{session_id:string}>();
    if (!owned) throw new ApiError(404, "terminal_session_not_found");
  }
  const result = beforeMode
    ? await env.DB.prepare(
      "SELECT id,owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,created_at,status FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND id<? AND (? IS NULL OR session_id=?) ORDER BY id DESC LIMIT ?"
    ).bind(identity.ownerId, identity.installationId, cursor, sessionId, sessionId, limit).all<TerminalMessageRow>()
    : await env.DB.prepare(
      "SELECT id,owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,created_at,status FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND id>? AND (? IS NULL OR session_id=?) ORDER BY id ASC LIMIT ?"
    ).bind(identity.ownerId, identity.installationId, cursor, sessionId, sessionId, limit).all<TerminalMessageRow>();
  const rows = result.results || [];
  if (beforeMode) rows.reverse();
  const keyring = await resolveKeyring(env);
  const messages = await Promise.all(rows.map(async (row) => {
    const aad = terminalAad(identity.ownerId, row.installation_id, row.direction, row.client_message_id);
    const decrypted = await decryptPayload(row.body_ciphertext, row.body_nonce, row.encryption_key_id, aad, row.body_digest, keyring);
    if (typeof decrypted.text !== "string") throw new ApiError(503, "terminal_message_integrity_failure");
    return { id: row.id, session_id: row.session_id, direction: row.direction, client_message_id: row.client_message_id, text: decrypted.text, created_at: row.created_at, status: row.status };
  }));
  const nextCursor = messages.length
    ? (beforeMode ? messages[0].id : messages[messages.length - 1].id)
    : cursor;
  return response({ messages, next_cursor: nextCursor }, 200, requestId);
}
async function terminalClaim(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const data = await parseTerminalBody(body);
  const limit = data.limit === undefined ? 10 : data.limit;
  if (typeof limit !== "number" || !Number.isSafeInteger(limit) || limit < 1 || limit > 10) throw new ApiError(400, "invalid_claim_limit");
  const rows = await env.DB.prepare(
    "UPDATE dw_terminal_messages SET status='claimed', claimed_by=?, claimed_at=unixepoch(), updated_at=unixepoch() " +
    "WHERE id IN (SELECT id FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND direction='owner_to_dw' " +
    "AND (status='pending' OR (status='claimed' AND claimed_at < unixepoch()-600)) ORDER BY id ASC LIMIT ?) " +
    "RETURNING id,owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,created_at,status"
  ).bind(identity.installationId, identity.ownerId, identity.installationId, limit).all<TerminalMessageRow>();
  const keyring = await resolveKeyring(env);
  const messages = await Promise.all((rows.results || []).map(async (row) => {
    const aad = terminalAad(identity.ownerId, identity.installationId, "owner_to_dw", row.client_message_id);
    const decrypted = await decryptPayload(row.body_ciphertext, row.body_nonce, row.encryption_key_id, aad, row.body_digest, keyring);
    if (typeof decrypted.text !== "string") throw new ApiError(503, "terminal_message_integrity_failure");
    return { id: row.id, session_id: row.session_id, direction: row.direction, client_message_id: row.client_message_id, text: decrypted.text, created_at: row.created_at, status: row.status };
  }));
  return response({ messages }, 200, requestId);
}
async function terminalReply(body: Uint8Array, identity: Identity, env: Env, requestId: string, executionCtx?: WaitUntilContext): Promise<Response> {
  const data = await parseTerminalBody(body);
  const messageId = data.message_id;
  if (typeof messageId !== "number" || !Number.isSafeInteger(messageId) || messageId < 1) throw new ApiError(400, "invalid_message_id");
  const text = terminalText(data.text);
  const original = await env.DB.prepare(
    "SELECT id,status,claimed_by,session_id FROM dw_terminal_messages WHERE id=? AND owner_id=? AND installation_id=? AND direction='owner_to_dw'"
  ).bind(messageId, identity.ownerId, identity.installationId).first<{id:number;status:string;claimed_by:string|null}>();
  if (!original) throw new ApiError(404, "message_not_found");
  if (original.status !== "claimed" && original.status !== "processed") throw new ApiError(409, "message_not_claimed");
  if (original.status === "claimed" && original.claimed_by !== identity.installationId) throw new ApiError(403, "message_claim_owner_mismatch");
  const replyId = "reply:" + messageId;
  const encrypted = await encryptPayload({ text }, terminalAad(identity.ownerId, identity.installationId, "dw_to_owner", replyId), await resolveKeyring(env));
  await env.DB.batch([
    env.DB.prepare(
      "INSERT OR IGNORE INTO dw_terminal_messages (owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,status) " +
      "SELECT owner_id,installation_id,session_id,'dw_to_owner',?,?,?,?,?,'delivered' FROM dw_terminal_messages WHERE id=? AND status IN ('claimed','processed') AND (claimed_by=? OR claimed_by IS NULL)"
    ).bind(replyId, encrypted.ciphertext, encrypted.nonce, encrypted.keyId, encrypted.payloadDigest, messageId, identity.installationId),
    env.DB.prepare(
      "UPDATE dw_terminal_messages SET status='processed',claimed_by=NULL,claimed_at=NULL,updated_at=unixepoch() " +
      "WHERE id=? AND owner_id=? AND installation_id=? AND direction='owner_to_dw' AND status='claimed' AND claimed_by=?"
    ).bind(messageId, identity.ownerId, identity.installationId, identity.installationId),
  ]);
  const reply = await env.DB.prepare(
    "SELECT id,owner_id,installation_id,session_id,direction,client_message_id,body_ciphertext,body_nonce,encryption_key_id,body_digest,created_at,status FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND direction='dw_to_owner' AND client_message_id=?"
  ).bind(identity.ownerId, identity.installationId, replyId).first<TerminalMessageRow>();
  if (!reply) throw new ApiError(409, "reply_conflict");
  const decrypted = await decryptPayload(reply.body_ciphertext, reply.body_nonce, reply.encryption_key_id,
    terminalAad(identity.ownerId, identity.installationId, "dw_to_owner", replyId), reply.body_digest, await resolveKeyring(env));
  if (decrypted.text !== text) throw new ApiError(409, "reply_conflict");
  notifyTerminal(env, identity.ownerId, { type: "reply_available", cursor: reply.id }, executionCtx);
  return response({ message: { id: reply.id, direction: reply.direction, client_message_id: reply.client_message_id, text, created_at: reply.created_at, status: reply.status } }, 201, requestId);
}

const FEEDBACK_RATINGS = new Set(["helpful","too_long","unclear","incorrect","irrelevant"]);
async function terminalFeedbackWrite(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const data = await parseTerminalBody(body);
  const keys = ["message_id","rating","response_sha256","response_chars"];
  if (Object.keys(data).length !== keys.length || keys.some((key) => !(key in data))
    || typeof data.message_id !== "number" || !Number.isSafeInteger(data.message_id) || data.message_id < 1
    || typeof data.rating !== "string" || !FEEDBACK_RATINGS.has(data.rating)
    || typeof data.response_sha256 !== "string" || !/^[a-f0-9]{64}$/.test(data.response_sha256)
    || typeof data.response_chars !== "number" || !Number.isSafeInteger(data.response_chars)
    || data.response_chars < 1 || data.response_chars > 4000) {
    throw new ApiError(400, "invalid_terminal_feedback");
  }
  const targetId = data.message_id;
  const ownerMessage = await env.DB.prepare(
    "SELECT id,status FROM dw_terminal_messages WHERE id=? AND owner_id=? AND installation_id=? AND direction='owner_to_dw'"
  ).bind(targetId, identity.ownerId, identity.installationId).first<{id:number;status:string}>();
  const reply = await env.DB.prepare(
    "SELECT id FROM dw_terminal_messages WHERE owner_id=? AND installation_id=? AND direction='dw_to_owner' AND client_message_id=?"
  ).bind(identity.ownerId, identity.installationId, "reply:" + targetId).first<{id:number}>();
  if (!ownerMessage || ownerMessage.status !== "processed" || !reply) throw new ApiError(404, "feedback_target_not_found");
  await env.DB.prepare(
    "INSERT INTO dw_terminal_feedback (owner_id,installation_id,message_id,rating,response_sha256,response_chars) VALUES (?,?,?,?,?,?) " +
    "ON CONFLICT(owner_id,message_id) DO UPDATE SET installation_id=excluded.installation_id,rating=excluded.rating,response_sha256=excluded.response_sha256,response_chars=excluded.response_chars,created_at=unixepoch()"
  ).bind(identity.ownerId, identity.installationId, targetId, data.rating, data.response_sha256, data.response_chars).run();
  return response({ recorded: true, message_id: targetId, rating: data.rating }, 201, requestId);
}
async function terminalFeedbackSummary(identity: Identity, env: Env, requestId: string): Promise<Response> {
  const rows = await env.DB.prepare(
    "SELECT rating,COUNT(*) AS count FROM dw_terminal_feedback WHERE owner_id=? AND created_at >= unixepoch()-2592000 GROUP BY rating"
  ).bind(identity.ownerId).all<{rating:string;count:number}>();
  const ratings: Record<string, number> = { helpful: 0, too_long: 0, unclear: 0, incorrect: 0, irrelevant: 0 };
  for (const row of rows.results || []) if (FEEDBACK_RATINGS.has(row.rating)) ratings[row.rating] = Number(row.count);
  return response({ ratings, window_days: 30 }, 200, requestId);
}

const TRACE_EVENTS = new Set([
  "runner_claimed", "message_received", "context_loaded",
  "cross_session_memory_loaded", "cross_session_memory_no_match",
  "inference_started",
  "inference_chunk", "inference_completed", "reply_persisted",
  "execution_failed", "execution_completed", "tool_started", "tool_completed", "tool_failed",
]);
function traceInteger(value: unknown, maximum: number): number | null {
  if (value === undefined || value === null) return null;
  if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0 || value > maximum) {
    throw new ApiError(400, "invalid_trace_event");
  }
  return value;
}
function traceLabel(value: unknown, pattern: RegExp, maximum: number): string | null {
  if (value === undefined || value === null || value === "") return null;
  if (typeof value !== "string" || value.length > maximum || !pattern.test(value)) {
    throw new ApiError(400, "invalid_trace_event");
  }
  return value;
}
async function terminalTraceWrite(body: Uint8Array, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const data = await parseTerminalBody(body);
  if (Object.keys(data).length !== 1 || !Array.isArray(data.events) || data.events.length < 1 || data.events.length > 40) {
    throw new ApiError(400, "invalid_trace_batch");
  }
  const statements: D1Statement[] = [];
  for (const raw of data.events) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) throw new ApiError(400, "invalid_trace_event");
    const event = raw as Record<string, unknown>;
    const allowed = new Set(["event","message_id","reply_id","run_id","provider","model","duration_ms","chunk_count","char_count","processed_count","status","error_type","runtime_kind","capability","operation","source","outcome"]);
    if (Object.keys(event).some((key) => !allowed.has(key))) throw new ApiError(400, "invalid_trace_event");
    if (typeof event.event !== "string" || !TRACE_EVENTS.has(event.event)) throw new ApiError(400, "invalid_trace_event");
    const runId = traceLabel(event.run_id, /^[A-Za-z0-9._:-]{1,64}$/, 64);
    if (!runId) throw new ApiError(400, "invalid_trace_event");
    const messageId = traceInteger(event.message_id, Number.MAX_SAFE_INTEGER);
    const duration = traceInteger(event.duration_ms, 180000);
    if (event.event.startsWith("tool_")) {
      const capability = traceLabel(event.capability, /^(internet_research|github_public_read)$/, 32);
      const operation = traceLabel(event.operation, /^(search_public_information|read_public_repository|read_public_file)$/, 48);
      const source = traceLabel(event.source, /^(web_search|github_public)$/, 24);
      const outcome = traceLabel(event.outcome, /^(success|NetworkingUnavailable|RuntimeError|ValueError|OSError)$/, 32);
      const validPair = (capability === "internet_research" && operation === "search_public_information" && source === "web_search")
        || (capability === "github_public_read" && ["read_public_repository","read_public_file"].includes(operation || "") && source === "github_public");
      if (!validPair || (event.event === "tool_completed" && outcome !== "success")
        || (event.event === "tool_started" && outcome !== null)
        || (event.event === "tool_failed" && !outcome)) throw new ApiError(400, "invalid_trace_event");
      statements.push(env.DB.prepare(
        "INSERT INTO dw_terminal_tool_traces (owner_id,installation_id,message_id,run_id,event,capability,operation,source,outcome,duration_ms) VALUES (?,?,?,?,?,?,?,?,?,?)"
      ).bind(identity.ownerId, identity.installationId, messageId, runId, event.event, capability, operation, source, outcome, duration));
      continue;
    }
    if (["capability","operation","source","outcome"].some((key) => key in event)) throw new ApiError(400, "invalid_trace_event");
    const provider = traceLabel(event.provider, /^(local|inferway|unknown)$/, 16);
    const model = traceLabel(event.model, /^[A-Za-z0-9._:/-]{1,120}$/, 120);
    const status = traceLabel(event.status, /^[A-Za-z0-9._:-]{1,48}$/, 48);
    const errorType = traceLabel(event.error_type, /^[A-Za-z][A-Za-z0-9_]{0,63}$/, 64);
    const runtimeKind = traceLabel(event.runtime_kind, /^(github_actions_ephemeral|local)$/, 32);
    const replyId = traceInteger(event.reply_id, Number.MAX_SAFE_INTEGER);
    const chunks = traceInteger(event.chunk_count, 1000);
    const chars = traceInteger(event.char_count, 4000);
    const processed = traceInteger(event.processed_count, 10);
    statements.push(env.DB.prepare(
      "INSERT INTO dw_terminal_execution_traces (owner_id,installation_id,message_id,reply_id,run_id,event,provider,model,duration_ms,chunk_count,char_count,processed_count,status,error_type,runtime_kind) " +
      "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    ).bind(identity.ownerId, identity.installationId, messageId, replyId, runId, event.event,
      provider, model, duration, chunks, chars, processed, status, errorType, runtimeKind));
  }
  const result = await env.DB.batch(statements);
  const inserted = result.reduce((total, item) => total + Number(item.meta.changes || 0), 0);
  if (inserted !== statements.length) throw new ApiError(503, "trace_persistence_failed");
  return response({ accepted: inserted }, 201, requestId);
}

async function terminalTraceHistory(url: URL, identity: Identity, env: Env, requestId: string): Promise<Response> {
  const after = Number(url.searchParams.get("after"));
  const limit = Number(url.searchParams.get("limit"));
  const sessionId = url.searchParams.get("session_id");
  if (sessionId) {
    const owned = await env.DB.prepare(
      "SELECT session_id FROM dw_terminal_sessions WHERE session_id=? AND owner_id=? AND installation_id=? AND status='active'"
    ).bind(sessionId, identity.ownerId, identity.installationId).first<{session_id:string}>();
    if (!owned) throw new ApiError(404, "session_not_found");
  }
  const executionSql = sessionId
    ? "SELECT t.id,t.message_id,t.reply_id,t.run_id,t.event,t.provider,t.model,t.duration_ms,t.chunk_count,t.char_count,t.processed_count,t.status,t.error_type,t.runtime_kind,t.created_at " +
      "FROM dw_terminal_execution_traces t WHERE t.owner_id=? AND t.id>? AND EXISTS (SELECT 1 FROM dw_terminal_messages m WHERE m.id=t.message_id AND m.owner_id=t.owner_id AND m.installation_id=t.installation_id AND m.session_id=?) ORDER BY t.id DESC LIMIT ?"
    : "SELECT id,message_id,reply_id,run_id,event,provider,model,duration_ms,chunk_count,char_count,processed_count,status,error_type,runtime_kind,created_at FROM dw_terminal_execution_traces WHERE owner_id=? AND id>? ORDER BY id ASC LIMIT ?";
  const executionQuery = sessionId
    ? env.DB.prepare(executionSql).bind(identity.ownerId, after, sessionId, limit)
    : env.DB.prepare(executionSql).bind(identity.ownerId, after, limit);
  const result = await executionQuery.all();
  const traces = (result.results || []).map((row) => ({
    id: Number(row.id), message_id: row.message_id == null ? null : Number(row.message_id),
    reply_id: row.reply_id == null ? null : Number(row.reply_id), run_id: row.run_id,
    event: row.event, provider: row.provider, model: row.model, duration_ms: row.duration_ms,
    chunk_count: row.chunk_count, char_count: row.char_count, processed_count: row.processed_count,
    status: row.status, error_type: row.error_type, runtime_kind: row.runtime_kind,
    created_at: Number(row.created_at),
  }));
  const toolSql = sessionId
    ? "SELECT t.id,t.message_id,t.run_id,t.event,t.capability,t.operation,t.source,t.outcome,t.duration_ms,t.created_at FROM dw_terminal_tool_traces t WHERE t.owner_id=? AND t.id>? AND EXISTS (SELECT 1 FROM dw_terminal_messages m WHERE m.id=t.message_id AND m.owner_id=t.owner_id AND m.installation_id=t.installation_id AND m.session_id=?) ORDER BY t.id DESC LIMIT ?"
    : "SELECT id,message_id,run_id,event,capability,operation,source,outcome,duration_ms,created_at FROM dw_terminal_tool_traces WHERE owner_id=? AND id>? ORDER BY id ASC LIMIT ?";
  const toolQuery = sessionId
    ? env.DB.prepare(toolSql).bind(identity.ownerId, after, sessionId, limit)
    : env.DB.prepare(toolSql).bind(identity.ownerId, after, limit);
  const toolResult = await toolQuery.all();
  const toolTraces = (toolResult.results || []).map((row) => ({
    id: Number(row.id), message_id: row.message_id == null ? null : Number(row.message_id),
    run_id: row.run_id, event: row.event, capability: row.capability, operation: row.operation,
    source: row.source, outcome: row.outcome, duration_ms: row.duration_ms,
    created_at: Number(row.created_at),
  }));
  return response({ traces, tool_traces: toolTraces,
    next_cursor: traces.reduce((max, row) => Math.max(max, row.id), after),
    next_tool_cursor: toolTraces.reduce((max, row) => Math.max(max, row.id), after) }, 200, requestId);
}

function decodeResearchHtml(value: string): string {
  return value.replace(/<[^>]*>/g, " ").replace(/&amp;/g, "&").replace(/&quot;/g, '"')
    .replace(/&#39;|&apos;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">")
    .replace(/&nbsp;/g, " ").replace(/&#(\d+);/g, (_match, code) => String.fromCharCode(Number(code)))
    .replace(/\s+/g, " ").trim();
}

function parseResearchResults(html: string, provider: "duckduckgo_html" | "bing_rss" | "google_html", limit: number): Array<{title:string;snippet:string;url:string;source:string}> {
  const results: Array<{title:string;snippet:string;url:string;source:string}> = [];
  const add = (href: string, rawTitle: string, rawSnippet: string) => {
    let target: URL;
    try {
      const link = new URL(href.replace(/&amp;/g, "&"), provider === "duckduckgo_html" ? "https://duckduckgo.com" : provider === "bing_rss" ? "https://www.bing.com" : "https://www.google.com");
      if (provider === "duckduckgo_html") {
        target = new URL(link.searchParams.get("uddg") || link.toString());
      } else if (provider === "google_html" && (link.hostname === "google.com" || link.hostname.endsWith(".google.com"))) {
        const redirected = link.searchParams.get("q") || link.searchParams.get("url");
        if (!redirected) return;
        target = new URL(redirected);
      } else {
        target = link;
      }
    } catch { return; }
    const host = target.hostname.toLowerCase();
    if (target.protocol !== "https:" || !host || host === "duckduckgo.com" ||
        host.endsWith(".duckduckgo.com") || host === "bing.com" || host.endsWith(".bing.com") ||
        host === "google.com" || host.endsWith(".google.com") ||
        host === "localhost" || host.endsWith(".local")) return;
    const title = decodeResearchHtml(rawTitle).slice(0, 200);
    if (!title) return;
    results.push({
      title,
      snippet: decodeResearchHtml(rawSnippet).slice(0, 1200),
      url: target.toString().slice(0, 1000),
      source: "Web",
    });
  };
  if (provider === "bing_rss") {
    const items = Array.from(html.matchAll(/<item\b[^>]*>([\s\S]*?)<\/item>/gi));
    for (const item of items) {
      const block = item[1];
      const title = block.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] || "";
      const link = block.match(/<link[^>]*>([\s\S]*?)<\/link>/i)?.[1] || "";
      const description = block.match(/<description[^>]*>([\s\S]*?)<\/description>/i)?.[1] || "";
      if (!title || !link) continue;
      add(link.replace(/^<!\[CDATA\[|\]\]>$/g, "").trim(), title.replace(/^<!\[CDATA\[|\]\]>$/g, ""), description);
      if (results.length >= limit) break;
    }
  } else if (provider === "duckduckgo_html") {
    const anchors = Array.from(html.matchAll(/<a\b[^>]*>([\s\S]*?)<\/a>/gi));
    const snippets = Array.from(html.matchAll(/<(?:a|div|td)[^>]*class="[^"]*result__snippet[^"]*"[^>]*>([\s\S]*?)<\/(?:a|div|td)>/gi));
    for (const match of anchors) {
      const opening = match[0].slice(0, match[0].indexOf(">") + 1);
      if (!/class="[^"]*result__a[^"]*"/i.test(opening)) continue;
      const href = opening.match(/href="([^"]+)"/i)?.[1];
      if (!href) continue;
      add(href, match[1], snippets[results.length]?.[1] || "");
      if (results.length >= limit) break;
    }
  } else {
    const anchors = Array.from(html.matchAll(/<a\b[^>]*href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/gi));
    for (const anchor of anchors) {
      const title = anchor[2].match(/<h3\b[^>]*>([\s\S]*?)<\/h3>/i)?.[1];
      if (!title) continue;
      const position = anchor.index ?? 0;
      const nearby = html.slice(position, position + 5000);
      const snippet = nearby.match(/class="[^"]*(?:VwiC3b|aCOpRe)[^"]*"[^>]*>([\s\S]*?)<\/div>/i)?.[1] || "";
      add(anchor[1], title, snippet);
      if (results.length >= limit) break;
    }
  }
  return results;
}

function validateResearchSourceUrl(raw: string): URL {
  let target: URL;
  try { target = new URL(raw); } catch { throw new ApiError(400, "invalid_source_url"); }
  const host = target.hostname.toLowerCase().replace(/\.$/, "");
  const ipv4 = /^(?:\d{1,3}\.){3}\d{1,3}$/.test(host);
  if (target.protocol !== "https:" || target.username || target.password
    || (target.port !== "" && target.port !== "443")
    || !host.includes(".") || host.includes(":") || ipv4
    || host === "localhost" || host.endsWith(".localhost") || host.endsWith(".local")
    || host.endsWith(".internal") || host.endsWith(".test")
    || host === "metadata.google.internal" || host === "169.254.169.254"
    || host === "dw-memory-worker.denzumaru.workers.dev") {
    throw new ApiError(400, "invalid_source_url");
  }
  return target;
}

function extractResearchPage(html: string): { title: string; text: string } {
  const title = (html.match(/<title[^>]*>([\s\S]*?)<\/title>/i)?.[1] || "")
    .replace(/<[^>]*>/g, " ").replace(/\s+/g, " ").trim().slice(0, 240);
  const text = html
    .replace(/<!--[\s\S]*?-->/g, " ")
    .replace(/<(script|style|noscript|svg|nav|footer|header)[^>]*>[\s\S]*?<\/\1>/gi, " ")
    .replace(/<(br|\/p|\/div|\/li|\/h[1-6])\s*[^>]*>/gi, "\n")
    .replace(/<[^>]+>/g, " ")
    .replace(/&nbsp;|&#160;/gi, " ")
    .replace(/&amp;/gi, "&").replace(/&quot;/gi, '"').replace(/&#39;|&apos;/gi, "'")
    .replace(/&lt;/gi, "<").replace(/&gt;/gi, ">")
    .replace(/&#(\d+);/g, (_match, code: string) => String.fromCodePoint(Math.min(Number(code), 0x10ffff)))
    .replace(/&#x([0-9a-f]+);/gi, (_match, code: string) => String.fromCodePoint(Math.min(parseInt(code, 16), 0x10ffff)))
    .replace(/[ \t]+/g, " ").replace(/\n\s+/g, "\n").replace(/\n{3,}/g, "\n\n")
    .trim();
  return { title, text };
}

async function researchRead(url: URL, requestId: string): Promise<Response> {
  const raw = url.searchParams.get("url") || "";
  if (raw.length < 12 || raw.length > 1_800) return error(400, "invalid_source_url", requestId);
  let target: URL;
  try { target = validateResearchSourceUrl(raw); }
  catch (failure) { return error(failure instanceof ApiError ? failure.status : 400, "invalid_source_url", requestId); }

  for (let redirects = 0; redirects <= 2; redirects += 1) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 4_000);
    try {
      const upstream = await fetch(target.toString(), {
        method: "GET",
        headers: {
          accept: "text/html, application/xhtml+xml, text/plain;q=0.9",
          "user-agent": "Mozilla/5.0 (compatible; DW-ResearchReader/1.0)",
        },
        redirect: "manual",
        signal: controller.signal,
      });
      if (upstream.status >= 300 && upstream.status < 400) {
        const location = upstream.headers.get("location");
        await upstream.body?.cancel();
        if (!location || redirects === 2) return error(502, "source_redirect_unavailable", requestId);
        try { target = validateResearchSourceUrl(new URL(location, target).toString()); }
        catch { return error(502, "source_redirect_blocked", requestId); }
        continue;
      }
      if (!upstream.ok) {
        await upstream.body?.cancel();
        return error(502, "source_unavailable", requestId);
      }
      const contentType = (upstream.headers.get("content-type") || "").split(";")[0].trim().toLowerCase();
      if (!["text/html", "application/xhtml+xml", "text/plain"].includes(contentType)) {
        await upstream.body?.cancel();
        return error(415, "unsupported_source_type", requestId);
      }
      const body = await readBoundedResponseText(upstream, 128_000);
      const extracted = contentType === "text/plain"
        ? { title: target.hostname, text: body.replace(/\s+/g, " ").trim() }
        : extractResearchPage(body);
      if (extracted.text.length < 80) return error(422, "source_text_unavailable", requestId);
      return response({
        url: target.toString(),
        title: extracted.title || target.hostname,
        text: extracted.text.slice(0, 10_000),
        content_type: contentType,
        extracted_chars: Math.min(extracted.text.length, 10_000),
      }, 200, requestId);
    } catch (failure) {
      if (failure instanceof ApiError) return error(failure.status, failure.code, requestId);
      return error(502, failure instanceof Error && failure.name === "AbortError" ? "source_timeout" : "source_unavailable", requestId);
    } finally {
      clearTimeout(timeout);
    }
  }
  return error(502, "source_unavailable", requestId);
}

async function researchSearch(url: URL, env: Env, requestId: string): Promise<Response> {
  const query = (url.searchParams.get("q") || "").trim();
  const limit = Number(url.searchParams.get("limit") || "5");
  if (query.length < 3 || query.length > 160 || !Number.isSafeInteger(limit) || limit < 1 || limit > 5) {
    return error(400, "invalid_query", requestId);
  }
  const queryHash = await sha256Hex(encoder.encode(query.toLocaleLowerCase("en-US")));
  const now = Math.floor(Date.now() / 1000);
  try {
    const cached = await env.DB.prepare(
      "SELECT results_json, retrieved_at, expires_at FROM dw_research_cache WHERE query_hash = ? AND expires_at > ?"
    ).bind(queryHash, now).first<{ results_json: string; retrieved_at: number; expires_at: number }>();
    if (cached) {
      const results = JSON.parse(cached.results_json) as unknown;
      if (Array.isArray(results) && results.length <= 5) {
        return response({ query, source: "d1-cache", retrieved_at: cached.retrieved_at, expires_at: cached.expires_at, results }, 200, requestId);
      }
    }
  } catch {
    return error(503, "research_cache_unavailable", requestId);
  }

  // DuckDuckGo is primary. Bing's public HTML results are a no-key fallback when
  // DDG blocks Worker egress or changes its response. Never follow redirects.
  const providers = [
    { source: "duckduckgo_html" as const, endpoint: "https://html.duckduckgo.com/html/" },
    { source: "bing_rss" as const, endpoint: "https://www.bing.com/search" },
    { source: "google_html" as const, endpoint: "https://www.google.com/search" },
  ];
  let results: Array<{title:string;snippet:string;url:string;source:string}> = [];
  let source = "";
  const providerDiagnostics: Array<{provider:string;status:string}> = [];
  const deadline = Date.now() + 8_000;
  for (const provider of providers) {
    const remaining = deadline - Date.now();
    if (remaining <= 0) {
      providerDiagnostics.push({ provider: provider.source, status: "deadline_exceeded" });
      break;
    }
    const endpoint = new URL(provider.endpoint);
    endpoint.searchParams.set("q", query);
    if (provider.source === "bing_rss") endpoint.searchParams.set("format", "rss");
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), Math.min(2_700, remaining));
    try {
      const upstream = await fetch(endpoint.toString(), {
        method: "GET",
        headers: {
          accept: "text/html",
          "user-agent": "Mozilla/5.0 (compatible; DW-WebSearch/1.0)",
        },
        redirect: "manual",
        signal: controller.signal,
      });
      if (!upstream.ok || (upstream.status >= 300 && upstream.status < 400)) {
        providerDiagnostics.push({ provider: provider.source, status: `http_${upstream.status}` });
        await upstream.body?.cancel();
        continue;
      }
      const html = await readBoundedResponseText(upstream, 128_000);
      const parsed = parseResearchResults(html, provider.source, limit);
      if (parsed.length) {
        results = parsed;
        source = provider.source;
        break;
      }
      providerDiagnostics.push({ provider: provider.source, status: "no_parseable_results" });
    } catch (failure) {
      if (failure instanceof ApiError) return error(failure.status, failure.code, requestId);
      providerDiagnostics.push({
        provider: provider.source,
        status: failure instanceof Error && failure.name === "AbortError" ? "timeout" : "network_error",
      });
      // Continue within the shared deadline; never expose upstream body or request data.
    } finally {
      clearTimeout(timeout);
    }
  }
  if (!source) {
    return response({ error: "research_source_unavailable", provider_diagnostics: providerDiagnostics }, 502, requestId);
  }

  const expiresAt = now + 1800;
  try {
    await env.DB.prepare(
      "INSERT INTO dw_research_cache (query_hash, results_json, retrieved_at, expires_at) VALUES (?, ?, ?, ?) " +
      "ON CONFLICT(query_hash) DO UPDATE SET results_json=excluded.results_json, retrieved_at=excluded.retrieved_at, expires_at=excluded.expires_at"
    ).bind(queryHash, JSON.stringify(results), now, expiresAt).run();
  } catch {
    return error(503, "research_cache_unavailable", requestId);
  }
  return response({ query, source, retrieved_at: now, expires_at: expiresAt, results }, 200, requestId);
}

export async function handleMemoryRequest(request: Request, env: Env, executionCtx?: WaitUntilContext): Promise<Response> {
  const requestId = crypto.randomUUID();
  const url = new URL(request.url);
  if (url.pathname === "/chat") {
    if (request.method.toUpperCase() !== "GET") return error(405, "method_not_allowed", requestId);
    // The chat page does not consume URL parameters; tolerate app/browser-added query strings.
    return createChatPageResponse();
  }
  let routeName: ReturnType<typeof route>;
  try { routeName = route(url, request.method.toUpperCase()); }
  catch (e) { return error(e instanceof ApiError ? e.status : 400, e instanceof ApiError ? e.code : "invalid_request", requestId); }
  if (!routeName) return error(404, "not_found", requestId);
  if (routeName === "health") return response({ status: "ok", service: "dw-memory-worker" }, 200, requestId);
  const submittedInstallationId = request.headers.get("x-dw-installation-id") || "";
  const validSubmittedInstallationId = /^[A-Za-z0-9_-]{1,96}$/.test(submittedInstallationId);
  if (routeName === "ready" || routeName === "installations" || routeName === "enroll" || routeName === "revoke" || routeName === "upload" || routeName === "download" || routeName === "state" || routeName === "snapshot_save" || routeName === "snapshot_load" || routeName === "research_search" || routeName === "research_read" || routeName.startsWith("terminal_")) {
    if (!env.RATE_LIMITER || typeof env.RATE_LIMITER.limit !== "function") {
      return error(503, "rate_limiter_unavailable", requestId);
    }
    try {
      const rateLimitKey = routeName === "ready"
        ? "ready:public"
        : validSubmittedInstallationId
          ? await sha256Hex(encoder.encode("preauth:" + submittedInstallationId))
          : "invalid-installation";
      const allowed = await env.RATE_LIMITER.limit({ key: rateLimitKey });
      if (!allowed.success) return error(429, "rate_limited", requestId);
    } catch { return error(503, "rate_limiter_unavailable", requestId); }
  }
  if (routeName === "ready") {
    try {
      await resolveKeyring(env);
      const objects = await env.DB.prepare(
        "SELECT name FROM sqlite_master WHERE type IN ('table', 'trigger') AND name IN (" +
        "'dw_schema_migrations','dw_installations','dw_gateway_nonces','dw_memory_events','dw_memory_snapshots','dw_snapshot_heads'," +
        "'dw_memory_tombstones','dw_sync_cursors','dw_integrity_checkpoints','dw_security_audit','dw_terminal_messages'," +
        "'dw_memory_events_immutable_update','dw_memory_events_immutable_delete'," +
        "'dw_memory_snapshots_immutable_update','dw_memory_snapshots_immutable_delete'," +
        "'dw_memory_snapshots_version_guard','dw_memory_tombstones_immutable_update'," +
        "'dw_memory_tombstones_immutable_delete','dw_research_cache','dw_terminal_sessions','dw_integrity_checkpoints_immutable_update'," +
        "'dw_integrity_checkpoints_immutable_delete','dw_security_audit_immutable_update','dw_security_audit_immutable_delete','dw_terminal_execution_traces','dw_terminal_feedback','dw_terminal_tool_traces')"
      ).all<{ name: string }>();
      const names = new Set((objects.results || []).map((item) => item.name));
      const required = [
        "dw_schema_migrations", "dw_installations", "dw_gateway_nonces", "dw_memory_events", "dw_memory_snapshots",
        "dw_snapshot_heads", "dw_memory_tombstones", "dw_sync_cursors", "dw_integrity_checkpoints",
        "dw_security_audit", "dw_terminal_messages", "dw_memory_events_immutable_update", "dw_memory_events_immutable_delete",
        "dw_memory_snapshots_immutable_update", "dw_memory_snapshots_immutable_delete",
        "dw_memory_snapshots_version_guard", "dw_memory_tombstones_immutable_update",
        "dw_memory_tombstones_immutable_delete", "dw_research_cache", "dw_terminal_sessions", "dw_integrity_checkpoints_immutable_update",
        "dw_integrity_checkpoints_immutable_delete", "dw_security_audit_immutable_update",
        "dw_security_audit_immutable_delete", "dw_terminal_execution_traces", "dw_terminal_feedback", "dw_terminal_tool_traces",
      ];
      if (!required.every((name) => names.has(name))) return error(503, "not_ready", requestId);
      const schema = await env.DB.prepare(
        "SELECT schema_fingerprint FROM dw_schema_migrations WHERE version = '0002'"
      ).first<{ schema_fingerprint: string }>();
      if (schema?.schema_fingerprint !== "a0c60012ebf7c98887cde38b5c8760f79463d1db6cb289bef7d1853b32709d16") {
        return error(503, "schema_version_mismatch", requestId);
      }
      return response({ status: "ready", service: "dw-memory-worker" }, 200, requestId);
    } catch { return error(503, "not_ready", requestId); }
  }
  let body: Uint8Array;
  try { body = await readBody(request); }
  catch (e) { return error(e instanceof ApiError ? e.status : 400, e instanceof ApiError ? e.code : "invalid_request", requestId); }
  if (routeName !== "enroll" && routeName !== "revoke" && routeName !== "upload" && routeName !== "snapshot_save" && routeName !== "terminal_send" && routeName !== "terminal_session_create" && routeName !== "terminal_claim" && routeName !== "terminal_reply" && routeName !== "terminal_trace_write" && routeName !== "terminal_feedback_write" && body.byteLength > 0) return error(400, "unexpected_request_body", requestId);
  if ((routeName === "enroll" || routeName === "revoke" || routeName === "upload" || routeName === "snapshot_save" || routeName === "terminal_send" || routeName === "terminal_session_create" || routeName === "terminal_claim" || routeName === "terminal_reply" || (routeName === "terminal_trace_write" || routeName === "terminal_feedback_write")) && request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
    return error(415, "invalid_content_type", requestId);
  }
  let identity: Identity;
  try { identity = await authenticate(request, body, env, requestId); }
  catch (e) { return error(e instanceof ApiError ? e.status : 503, e instanceof ApiError ? e.code : "memory_service_unavailable", requestId); }
  if (!env.RATE_LIMITER || typeof env.RATE_LIMITER.limit !== "function") return error(503, "rate_limiter_unavailable", requestId);
  try {
    const allowed = await env.RATE_LIMITER.limit({ key: await sha256Hex(encoder.encode("installation:" + identity.installationId)) });
    if (!allowed.success) return error(429, "rate_limited", requestId);
  } catch { return error(503, "rate_limiter_unavailable", requestId); }
  try {
    if (routeName === "installations") return await listInstallations(identity, env, requestId);
    if (routeName === "enroll") return await enrollInstallation(body, identity, env, requestId);
    if (routeName === "revoke") return await revokeInstallation(body, identity, env, requestId);
    if (routeName === "upload") return await upload(request, body, identity, env, requestId);
    if (routeName === "snapshot_save") return await saveTaskLedgerSnapshot(body, identity, env, requestId);
    if (routeName === "snapshot_load") return await loadTaskLedgerSnapshot(identity, env, requestId);
    if (routeName === "terminal_send") return await terminalSend(body, identity, env, requestId, executionCtx);
    if (routeName === "terminal_sessions_list") return await terminalSessionsList(identity, env, requestId);
    if (routeName === "terminal_session_create") return await terminalSessionCreate(body, identity, env, requestId);
    if (routeName === "terminal_history") return await terminalHistory(url, identity, env, requestId);
    if (routeName === "terminal_claim") return await terminalClaim(body, identity, env, requestId);
    if (routeName === "terminal_reply") return await terminalReply(body, identity, env, requestId, executionCtx);
    if (routeName === "terminal_trace_write") return await terminalTraceWrite(body, identity, env, requestId);
    if (routeName === "terminal_feedback_write") return await terminalFeedbackWrite(body, identity, env, requestId);
    if (routeName === "terminal_feedback_summary") return await terminalFeedbackSummary(identity, env, requestId);
    if (routeName === "terminal_trace_history") return await terminalTraceHistory(url, identity, env, requestId);
    if (routeName === "terminal_stream") return await terminalStream(request, identity, env);
    if (routeName === "research_search") return await researchSearch(url, env, requestId);
    if (routeName === "research_read") return await researchRead(url, requestId);
    if (routeName === "download") return await download(url, identity, env, requestId);
    return await syncState(identity, env, requestId);
  } catch (e) {
    if (e instanceof ApiError) return error(e.status, e.code, requestId);
    return error(503, "memory_service_unavailable", requestId);
  }
}
const worker = {
  fetch(request: Request, env: Env, executionCtx: WaitUntilContext): Promise<Response> {
    return handleMemoryRequest(request, env, executionCtx);
  },
};
export default worker;
