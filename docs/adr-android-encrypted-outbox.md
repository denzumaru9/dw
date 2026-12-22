# ADR: Android encrypted terminal outbox

- Status: implementation in progress; Android/device acceptance NOT RUN.
- The native Android app stores unsent owner messages in a bounded SharedPreferences payload encrypted with AES-256-GCM using a dedicated Android Keystore key alias.
- Each queued message receives a stable UUID before the first network attempt. Retries reuse the same ID so the gateway's existing unique client-message key can deduplicate a request whose server response was lost.
- The queue is capped at 100 messages and each message is capped at 4,000 characters. The encrypted queue remains in app-private storage and is not included in Android backup (`allowBackup=false`).
- The app attempts to flush the queue when authenticated and during its existing inbox polling cycle. Successful sends are removed only after an HTTP success response; failed sends remain queued for a later retry.
- Logout does not silently discard pending messages. They remain encrypted locally and can be delivered after the owner authenticates again.
- If the Keystore key becomes invalid or the ciphertext cannot be decrypted, the queue is not overwritten automatically; the app surfaces an actionable storage error. Recovery may require owner action and could require clearing app data, which would discard pending messages.
- This is a bounded foreground/polling retry path, not a guarantee of background delivery while Android suspends or terminates the app. WorkManager/background scheduling, notification behavior, and device-specific acceptance remain future work.
- Validation: Android build, instrumentation, offline/reconnect tests, duplicate-delivery tests, and device acceptance remain NOT RUN until all roadmap implementation is complete.
