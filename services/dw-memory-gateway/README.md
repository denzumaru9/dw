# DW Memory Gateway

A narrow Cloudflare Worker entry point for the dedicated DW memory API. This package is source-only until the owner separately approves cloud resource provisioning, production secrets, deployment, and route activation.

## Local checks

Requires Node.js 24 (the Cloudflare `cf` CLI package is pinned in `package.json`).

```bash
npm install
npm run typecheck
npm test
```

For local Worker development, copy `.dev.vars.example` to `.dev.vars` and replace every placeholder with local-only values before running `npm run dev`. The example file intentionally contains invalid placeholder values and an empty installation registry, so it cannot authenticate an installation.

## Runtime configuration

- `DW_API_ORIGIN`: fixed HTTPS origin of the dedicated Railway DW API. It must contain only the origin, not a path, query, or fragment. Placeholder, localhost, and test-only origins are rejected.
- `DW_GATEWAY_HMAC_KEY`: separate gateway-to-service HMAC-SHA-256 secret, at least 32 bytes. It is not an installation token.
- `DW_GATEWAY_KEY_ID`: non-secret version identifier sent with every signed request (for example, `dw-gateway-v1`).
- `INSTALLATION_REGISTRY`: JSON secret containing installation IDs, SHA-256 hashes of installation tokens, active/revoked status, and optional Unix expiry timestamps. Raw installation tokens are never stored in this registry.
- `RATE_LIMITER`: Cloudflare rate-limit binding, currently configured at 60 requests per minute per installation key. Provider rate limits can be location-scoped/approximate; the Railway API must still enforce strict transactional quotas.

Registry shape:

```json
{
  "installations": [
    {
      "installation_id": "install-01",
      "token_sha256": "<64 lowercase hexadecimal characters>",
      "status": "active",
      "expires_at": null
    }
  ]
}
```

Only the three approved memory routes are forwarded: event batch upload, event download, and sync-state. Client-provided host/forwarding headers and the raw installation Authorization header are never forwarded. The upstream origin is read only from owner-controlled configuration.

## Signed upstream request contract

The Worker signs the newline-separated canonical fields below with HMAC-SHA-256:

1. HTTP method
2. Exact path and query
3. Unix timestamp in seconds
4. Fresh UUID nonce
5. SHA-256 digest of the exact request body (empty body for GET)
6. Authenticated installation ID
7. Gateway key ID

The signature and fields are sent as `X-DW-Gateway-*` headers, including `X-DW-Gateway-Key-ID`. The Railway API must independently verify the key ID/signature, confirm that the installation is still active in its PostgreSQL registry, reject timestamps outside its allowed skew window, and atomically reserve each nonce in PostgreSQL with a uniqueness constraint before processing the request. This avoids adding a separate Cloudflare state store solely for replay protection. The service implementation must satisfy this contract before any live deployment.

## Rotation and revocation

- Rotate gateway HMAC keys with a new key ID. The Railway API must support a controlled overlap window for old/new key IDs; retire the old key only after the gateway switch is verified.
- For installation revocation, mark the registry entry `revoked` and revoke the corresponding installation in the Railway registry. Verify both edge and service-side revocation before considering the action complete.
- Replace expired installation credentials out of band; never put raw tokens in source, logs, URLs, SQLite, or this repository.

## Safety boundary

- No background synchronization is started by this Worker.
- Unknown downloaded event schemas are passed through unchanged so the local client can quarantine them without skipping its cursor.
- Invalid uploads, cross-installation event envelopes, missing configuration, missing rate-limit binding, oversized bodies, and upstream failures fail closed.
- No Cloudflare Worker, KV/DO namespace, production secret, route, domain, or deployment is created by this repository change.
- No ENCEP resource is reused or modified. The DW runtime retains its no-self-modification boundary.
