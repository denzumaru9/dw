# DW Terminal Web Chat — Design

## Intent
Provide an owner-facing browser chat at `/chat` on the existing DW Cloudflare Worker, so the owner can send a message and read DW's reply without an Android client.

## Goals
- Serve a self-contained responsive chat page at `GET /chat`.
- Reuse the existing authenticated `POST /v1/terminal/messages` and `GET /v1/terminal/history` routes.
- Authenticate in-browser using the existing installation ID, installation token, SHA-256 body digest, timestamp, random nonce, and HMAC-SHA256 signature contract.
- Keep the owner token in page memory only; never place it in URLs, cookies, localStorage, sessionStorage, IndexedDB, logs, or server-side state.
- Poll authenticated history at a bounded interval and render all message content using text nodes.
- Keep the page same-origin, dependency-free, and protected with a strict per-response CSP nonce.

## Non-goals
- No new database tables, schema migrations, auth protocol, token enrollment, Workers AI calls, paid services, Android work, or production deployment.
- No public/anonymous message endpoint.
- No WebSocket requirement; bounded polling is sufficient for the first usable chat surface.

## Security constraints
- Default installation ID is `dw-owner`; owner can edit it if needed.
- The owner must enter the existing raw installation token. It is used only in Authorization/HMAC headers and held in JavaScript memory until logout or page close.
- No token persistence in browser storage.
- No third-party scripts, fonts, images, analytics, or network origins.
- CSP: default-src none; nonce-bound inline script/style; connect-src self; frame-ancestors none; base-uri none; form-action none.
- No HTML injection from message content; render with `textContent`.
- Authenticated APIs continue to enforce the existing HMAC and D1 installation status checks and rate limits.

## Approaches
1. **Worker-served same-origin page (chosen):** add `GET /chat` to the existing Worker and call its existing authenticated APIs. This avoids a new host, CORS configuration, extra infrastructure, and credential forwarding.
2. Separate static hosting: would require another origin and CORS/security coordination without adding useful capability.
3. New chat API or auth token: duplicates the already working terminal message and HMAC contract, increasing risk and migration cost.

## UX
- Login screen asks for installation ID (prefilled `dw-owner`) and owner token.
- After login, a compact conversation view shows owner messages and DW replies, a message composer, send state, connection state, and logout.
- History loads on login and refreshes every 3 seconds; send immediately refreshes after the API accepts the message.
- On auth failure, stop polling and return to the login view without retaining the token.
- The UI must make clear that sending queues a message for the DW Runner; it does not imply an immediate response.

## Deployment
The change is developed and validated in a PR. Production Worker deployment is a separate operation and is not performed by CI.
