import { verifyInstallationToken } from "./auth";
import { ContractError, validateEventEnvelope } from "./contracts";
import { bodySha256, signGatewayRequest } from "./signing";

export const MAX_REQUEST_BYTES = 1_048_576;
export const MAX_RESPONSE_BYTES = 1_048_576;
export const MAX_BATCH_EVENTS = 100;

export interface RateLimitBinding {
  limit(input: { key: string; delta?: number }): Promise<{ success: boolean }>;
}

export interface Env {
  DW_API_ORIGIN?: string;
  DW_GATEWAY_HMAC_KEY?: string;
  DW_GATEWAY_KEY_ID?: string;
  INSTALLATION_REGISTRY?: string;
  RATE_LIMITER?: RateLimitBinding;
}

type Fetcher = (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;

class PayloadTooLargeError extends Error {}
class InvalidRequestError extends Error {}

interface Route {
  method: "GET" | "POST";
  pathAndQuery: string;
  kind: "upload" | "download" | "state";
}

function jsonResponse(
  payload: Record<string, unknown>,
  status: number,
  requestId: string = crypto.randomUUID(),
): Response {
  return new Response(JSON.stringify(payload), {
    status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
      "x-request-id": requestId,
    },
  });
}

function resolveRoute(url: URL, method: string): Route | Response {
  if (url.pathname === "/v1/memory/events:batch") {
    if (method !== "POST") return jsonResponse({ error: "method_not_allowed" }, 405);
    if (url.search) return jsonResponse({ error: "unexpected_query" }, 400);
    return { method: "POST", pathAndQuery: url.pathname, kind: "upload" };
  }
  if (url.pathname === "/v1/memory/events") {
    if (method !== "GET") return jsonResponse({ error: "method_not_allowed" }, 405);
    const keys = Array.from(url.searchParams.keys());
    if (
      keys.length !== 2
      || new Set(keys).size !== 2
      || !keys.includes("after")
      || !keys.includes("limit")
    ) return jsonResponse({ error: "invalid_query" }, 400);
    const after = url.searchParams.get("after");
    const limit = url.searchParams.get("limit");
    if (
      after === null || !/^\d+$/.test(after) || !Number.isSafeInteger(Number(after))
      || limit === null || !/^\d+$/.test(limit)
      || !Number.isSafeInteger(Number(limit)) || Number(limit) < 1 || Number(limit) > 500
    ) return jsonResponse({ error: "invalid_query" }, 400);
    return { method: "GET", pathAndQuery: url.pathname + url.search, kind: "download" };
  }
  if (url.pathname === "/v1/memory/sync-state") {
    if (method !== "GET") return jsonResponse({ error: "method_not_allowed" }, 405);
    if (url.search) return jsonResponse({ error: "unexpected_query" }, 400);
    return { method: "GET", pathAndQuery: url.pathname, kind: "state" };
  }
  return jsonResponse({ error: "not_found" }, 404);
}

function validateApiOrigin(value: string | undefined): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    if (
      parsed.protocol !== "https:"
      || !parsed.hostname
      || parsed.username
      || parsed.password
      || (parsed.pathname !== "" && parsed.pathname !== "/")
      || parsed.search
      || parsed.hash
    ) return null;
    const hostname = parsed.hostname.toLowerCase();
    if (
      hostname === "localhost"
      || hostname.endsWith(".localhost")
      || hostname.endsWith(".example")
      || hostname.endsWith(".invalid")
      || hostname.endsWith(".test")
    ) return null;
    return parsed.origin;
  } catch {
    return null;
  }
}

function validateGatewayKey(value: string | undefined): string | null {
  if (
    typeof value !== "string"
    || new TextEncoder().encode(value).byteLength < 32
    || /(replace[-_ ]?with|change[-_ ]?me|placeholder|test[-_ ]?only|example)/i.test(value)
  ) return null;
  return value;
}

function validateKeyId(value: string | undefined): string | null {
  return typeof value === "string" && /^[A-Za-z0-9._-]{1,32}$/.test(value) ? value : null;
}

function declaredBodyLength(request: Request): number | null {
  const value = request.headers.get("content-length");
  if (value === null) return null;
  if (!/^\d+$/.test(value)) throw new InvalidRequestError("Invalid content length.");
  const length = Number(value);
  if (!Number.isSafeInteger(length)) throw new InvalidRequestError("Invalid content length.");
  if (length > MAX_REQUEST_BYTES) throw new PayloadTooLargeError();
  return length;
}

async function readBoundedBody(request: Request): Promise<Uint8Array> {
  declaredBodyLength(request);
  if (!request.body) return new Uint8Array();
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_REQUEST_BYTES) {
        await reader.cancel();
        throw new PayloadTooLargeError();
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const body = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}

async function readBoundedResponse(response: Response): Promise<Uint8Array> {
  const contentLength = response.headers.get("content-length");
  if (contentLength && /^\d+$/.test(contentLength) && Number(contentLength) > MAX_RESPONSE_BYTES) {
    await response.body?.cancel();
    throw new PayloadTooLargeError();
  }
  if (!response.body) return new Uint8Array();
  const reader = response.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > MAX_RESPONSE_BYTES) {
        await reader.cancel();
        throw new PayloadTooLargeError();
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const body = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    body.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return body;
}

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  const buffer = new ArrayBuffer(bytes.byteLength);
  new Uint8Array(buffer).set(bytes);
  return buffer;
}

async function validateUploadBody(request: Request, bytes: Uint8Array, authenticatedInstallationId: string): Promise<void> {
  const contentType = request.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (contentType !== "application/json") throw new InvalidRequestError("JSON content type is required.");
  let parsed: unknown;
  try {
    parsed = JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    throw new InvalidRequestError("Request body is not valid JSON.");
  }
  if (
    parsed === null
    || typeof parsed !== "object"
    || Array.isArray(parsed)
    || Object.keys(parsed).length !== 1
    || !Array.isArray((parsed as { events?: unknown }).events)
  ) throw new InvalidRequestError("Upload body shape is invalid.");
  const events = (parsed as { events: unknown[] }).events;
  if (events.length < 1 || events.length > MAX_BATCH_EVENTS) {
    throw new InvalidRequestError("Upload batch size is invalid.");
  }
  const ids = new Set<string>();
  for (const event of events) {
    await validateEventEnvelope(event);
    if ((event as { installation_id: string }).installation_id !== authenticatedInstallationId) {
      throw new ContractError("Event belongs to a different installation.");
    }
    const eventId = (event as { event_id: string }).event_id;
    if (ids.has(eventId)) throw new InvalidRequestError("Upload batch contains duplicate event IDs.");
    ids.add(eventId);
  }
}

function safeJsonResponse(response: Response, bytes: Uint8Array, requestId: string): Response {
  const contentType = response.headers.get("content-type")?.split(";")[0].trim().toLowerCase();
  if (contentType !== "application/json") {
    return jsonResponse({ error: "invalid_upstream_response" }, 502, requestId);
  }
  let parsed: unknown;
  try {
    parsed = JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return jsonResponse({ error: "invalid_upstream_response" }, 502, requestId);
  }
  if (parsed === null || typeof parsed !== "object" || Array.isArray(parsed)) {
    return jsonResponse({ error: "invalid_upstream_response" }, 502, requestId);
  }
  return new Response(JSON.stringify(parsed), {
    status: response.status,
    headers: {
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff",
      "referrer-policy": "no-referrer",
      "x-request-id": requestId,
    },
  });
}

export async function handleRequest(
  request: Request,
  env: Env,
  fetchImpl: Fetcher = fetch,
): Promise<Response> {
  const requestId = crypto.randomUUID();
  const url = new URL(request.url);
  const route = resolveRoute(url, request.method.toUpperCase());
  if (route instanceof Response) {
    const routeHeaders = new Headers(route.headers);
    routeHeaders.set("x-request-id", requestId);
    return new Response(route.body, { status: route.status, headers: routeHeaders });
  }

  const apiOrigin = validateApiOrigin(env.DW_API_ORIGIN);
  const signingKey = validateGatewayKey(env.DW_GATEWAY_HMAC_KEY);
  const keyId = validateKeyId(env.DW_GATEWAY_KEY_ID);
  if (!apiOrigin || !signingKey || !keyId || !env.INSTALLATION_REGISTRY) {
    return jsonResponse({ error: "gateway_not_configured" }, 503, requestId);
  }

  try {
    declaredBodyLength(request);
  } catch (error) {
    if (error instanceof PayloadTooLargeError) return jsonResponse({ error: "request_too_large" }, 413, requestId);
    return jsonResponse({ error: "invalid_request" }, 400, requestId);
  }

  const credential = await verifyInstallationToken(
    request.headers.get("authorization"),
    env.INSTALLATION_REGISTRY,
  );
  if (!credential.ok) return jsonResponse({ error: credential.reason }, credential.status, requestId);

  if (!env.RATE_LIMITER || typeof env.RATE_LIMITER.limit !== "function") {
    return jsonResponse({ error: "rate_limiter_unavailable" }, 503, requestId);
  }
  try {
    const rate = await env.RATE_LIMITER.limit({ key: credential.installationId });
    if (!rate.success) return jsonResponse({ error: "rate_limited" }, 429, requestId);
  } catch {
    return jsonResponse({ error: "rate_limiter_unavailable" }, 503, requestId);
  }

  let body: Uint8Array<ArrayBufferLike> = new Uint8Array();
  try {
    if (route.method === "POST") {
      body = await readBoundedBody(request);
      await validateUploadBody(request, body, credential.installationId);
    } else if (request.body !== null) {
      const getBody = await readBoundedBody(request);
      if (getBody.byteLength > 0) return jsonResponse({ error: "unexpected_request_body" }, 400, requestId);
    }
  } catch (error) {
    if (error instanceof PayloadTooLargeError) return jsonResponse({ error: "request_too_large" }, 413, requestId);
    if (error instanceof ContractError || error instanceof InvalidRequestError) {
      return jsonResponse({ error: "invalid_request" }, 400, requestId);
    }
    return jsonResponse({ error: "invalid_request" }, 400, requestId);
  }

  // The Railway API validates timestamp skew and atomically records nonce use
  // in PostgreSQL; this avoids introducing separate Cloudflare replay storage.
  const timestamp = Math.floor(Date.now() / 1_000).toString();
  const nonce = crypto.randomUUID();
  const bodyDigest = await bodySha256(body);
  let signature: string;
  try {
    signature = await signGatewayRequest({
      method: route.method,
      pathAndQuery: route.pathAndQuery,
      timestamp,
      nonce,
      bodyDigest,
      installationId: credential.installationId,
      keyId,
      secret: signingKey,
    });
  } catch {
    return jsonResponse({ error: "gateway_signing_unavailable" }, 503, requestId);
  }

  const headers = new Headers({
    accept: "application/json",
    "x-dw-installation-id": credential.installationId,
    "x-dw-gateway-key-id": keyId,
    "x-dw-gateway-timestamp": timestamp,
    "x-dw-gateway-nonce": nonce,
    "x-dw-body-sha256": bodyDigest,
    "x-dw-gateway-signature": signature,
  });
  if (route.method === "POST") headers.set("content-type", "application/json");

  const controller = new AbortController();
  const timeoutHandle = setTimeout(() => controller.abort(), 10_000);
  try {
    const upstream = await fetchImpl(apiOrigin + route.pathAndQuery, {
      method: route.method,
      headers,
      body: route.method === "POST" ? toArrayBuffer(body) : undefined,
      redirect: "manual",
      signal: controller.signal,
    });

    if (upstream.status >= 300 && upstream.status < 400) {
      await upstream.body?.cancel();
      return jsonResponse({ error: "upstream_redirect_blocked" }, 502, requestId);
    }
    if (!upstream.ok) {
      await upstream.body?.cancel();
      if ([400, 409, 413, 422, 429].includes(upstream.status)) {
        return jsonResponse({ error: "upstream_rejected" }, upstream.status, requestId);
      }
      return jsonResponse({ error: "upstream_unavailable" }, 502, requestId);
    }
    const responseBytes = await readBoundedResponse(upstream);
    return safeJsonResponse(upstream, responseBytes, requestId);
  } catch {
    return jsonResponse({ error: "upstream_unavailable" }, 502, requestId);
  } finally {
    clearTimeout(timeoutHandle);
  }
}

const worker = {
  fetch(request: Request, env: Env): Promise<Response> {
    return handleRequest(request, env);
  },
};

export default worker;
