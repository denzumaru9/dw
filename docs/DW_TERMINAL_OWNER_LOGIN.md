# DW Terminal — Owner login and token enrollment

## Current endpoint

- HTTPS gateway: `https://dw-memory-worker.denzumaru.workers.dev`
- Owner installation ID: `dw-owner`
- Android app: native debug APK; this is not a public-user signup/login system. It authenticates the owner using the existing installation token and request HMAC.

## Important

The D1 installation record stores only the SHA-256 hash of the owner token. The raw token cannot be recovered from D1 or from the GitHub Actions secret. If the owner did not save the original token, issue a replacement and update the existing owner record. Never use a GitHub Personal Access Token as the Android owner token.

## Owner token recovery (manual, secret stays in owner's trusted terminal)

1. In a trusted Codespaces terminal, generate a fresh token and its hash locally:

   ```bash
   python -c 'import secrets,hashlib; t=secrets.token_urlsafe(48); print("OWNER_TOKEN="+t); print("TOKEN_SHA256="+hashlib.sha256(t.encode()).hexdigest())'
   ```

2. Keep the terminal output private. Copy `TOKEN_SHA256` only into Cloudflare D1 Studio for database `dw-memory-db` (ID `19ca4701-b985-45b0-81da-f2870e9a88c4`). Run this parameterized-by-copy SQL, replacing the hash placeholder with the hash you generated:

   ```sql
   UPDATE dw_installations
   SET token_sha256 = '<TOKEN_SHA256>', status = 'active', revoked_at = NULL
   WHERE installation_id = 'dw-owner' AND owner_id = 'dw-owner';
   ```

   Confirm the statement changed exactly one row. Do not paste the raw token into D1, repository files, issues, logs, or chat. If it changes zero rows, stop and inspect the installation record read-only before proceeding.

3. In GitHub repository `denzumaru9/dw` → Settings → Secrets and variables → Actions, set/update:
   - `DW_TERMINAL_GATEWAY_URL` = `https://dw-memory-worker.denzumaru.workers.dev`
   - `DW_TERMINAL_INSTALLATION_ID` = `dw-owner`
   - `DW_TERMINAL_INSTALLATION_TOKEN` = the raw `OWNER_TOKEN` from your trusted terminal

   Secret values must remain private. The workflow runner uses this token to authenticate with the Worker; the Worker stores only its hash.

4. Open DW Terminal APK. The HTTPS gateway URL is prefilled. Paste the same raw `OWNER_TOKEN` into **Owner enrollment token**, press **Hubungkan & simpan**. The app first checks the gateway by requesting message history; it saves the token in Android Keystore only after the request succeeds. A failed check is shown as a login error, and the token is not saved. The app does not need your GitHub token.

5. Verify that the app can load message history and send a harmless message such as `/help`. Replies may take up to five minutes when GitHub Actions dispatch is unavailable; near-real-time dispatch is best-effort and depends on the Worker Durable Object being deployed/configured.

## Security and activation notes

- Do not send either token or its value in ChatGPT, public GitHub, issue comments, or logs.
- Do not update/deploy the Cloudflare Worker or migrate D1 as part of token recovery; this is an update to the existing installation hash only.
- If the D1 update or GitHub Actions secret configuration has not been done, the APK cannot authenticate yet. The APK alone cannot create an owner credential.
- Current APK is a debug build, not a signed Play Store release.
