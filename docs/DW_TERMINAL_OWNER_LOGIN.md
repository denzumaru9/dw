# DW Terminal — simple owner login

## What the owner does

The owner setup is reduced to one command in the trusted Codespaces terminal, followed by one token paste in the Android app. There is no manual SQL editing and no manual GitHub Actions secret entry.

From the root of the `denzumaru9/dw` repository, run:

```bash
bash scripts/setup-dw-terminal-owner.sh
```

The script:
1. Confirms the active GitHub repository and authenticated GitHub CLI session.
2. Performs a read-only check that the exact existing `dw-owner` row exists in the dedicated DW D1 database.
3. Generates a fresh random owner token locally and writes temporary files with owner-only permissions.
4. Sets the three required repository Actions secrets automatically using the GitHub CLI; the raw token is piped through stdin, never passed as a command-line argument.
5. Updates only the SHA-256 token hash for the existing `dw-owner` row, then verifies the exact new hash. The existing Android token remains valid until this final D1 update.
6. Removes temporary token files and prints the new raw owner token once.

Copy the token shown at the end into the APK's **Owner Token** field and tap the green connect control. The app verifies access by requesting `GET /v1/terminal/history?after=0&limit=50` before saving the token in Android Keystore. The Gateway must accept decimal pagination values; a malformed pagination validator will reject the login before token authentication. On later launches, the app automatically reconnects with the saved token; no repeated login is needed.

## Prerequisites

- Run the command inside the Codespaces terminal opened at the root of `denzumaru9/dw`.
- GitHub CLI (`gh`) must already be authenticated to an account with permission to update Actions secrets for this repository.
- The Cloudflare `cf` CLI must already be authenticated to the account containing the dedicated DW database.
- Python 3 must be available.
- The script refuses to proceed if the repository or existing owner D1 row does not match the expected DW resource.

## Safety

- The script never reads or prints existing secrets. It creates a replacement token because the original raw token cannot be recovered from its SHA-256 hash.
- The D1 operation changes only `token_sha256`, `status`, and `revoked_at` on the exact `dw-owner` row. It does not create/delete tables, touch other installations, or access ENCEP resources.
- The raw token is not stored in D1 or committed to Git. Temporary local files are created under ignored `.dw/enrollments/` with mode 0600 and removed after successful setup. If setup fails, the script retains those private files for recovery and prints their directory; do not commit or share it.
- The script updates the three existing runner Actions secrets: `DW_TERMINAL_GATEWAY_URL`, `DW_TERMINAL_INSTALLATION_ID`, and `DW_TERMINAL_INSTALLATION_TOKEN`.
- No Worker deployment, Durable Object migration, merge, paid service, or Cloudflare resource change is performed.
- If a setup step fails, do not paste a partial token into the app. Resolve the reported CLI/authentication issue and rerun the setup script.

## App behavior

- The gateway URL is preconfigured in the app; it is not shown on the login screen.
- The login screen remains the minimal Matrix-style black page with centered DW mark, masked owner-token field, and icon-only connect action.
- After a successful first login, Android Keystore stores the token. Subsequent launches attempt automatic reconnection.
- If the network is temporarily unavailable, the token remains stored and the login control remains available for retry.
- The command/message interface appears only after authentication.
- The app does not request or use a GitHub Personal Access Token.
