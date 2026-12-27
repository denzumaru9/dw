# ADR: Android encrypted terminal outbox

- Status: implementation in progress; Android/device acceptance NOT RUN.
- The native Android app stores unsent owner messages in a bounded SharedPreferences payload encrypted with AES-256-GCM using a dedicated Android Keystore key alias.
- Each queued message receives a stable UUID before the first network attempt. Retries reuse the same ID so the gateway's existing unique client-message key can deduplicate a request whose server response was lost.
- The queue is capped at 100 messages and each message is capped at 4,000 characters. The encrypted queue remains in app-private storage and is not included in Android backup (`allowBackup=false`).
- The app attempts to flush the queue when authenticated and during its existing inbox polling cycle. A network-constrained WorkManager one-time worker also resumes delivery when the app process is not active; exponential backoff is used for retryable send failures. Successful sends are removed only after an HTTP success response; failed sends remain queued for a later retry.
- Logout cancels queued outbox/inbox WorkManager jobs and clears the locally stored owner token, but does not silently discard pending messages. They remain encrypted locally and can be delivered after the owner authenticates again. WorkManager cancellation cannot revoke a network request that was already in flight.
- If the Keystore key becomes invalid or the ciphertext cannot be decrypted, the queue is not overwritten automatically; the app surfaces an actionable storage error. Recovery may require owner action and could require clearing app data, which would discard pending messages.
- WorkManager persists its scheduled work across process restarts and device reboots, subject to Android scheduling and network constraints. This is not a real-time delivery guarantee; force-stop, OEM battery restrictions, invalidated Keystore keys, or permanent authorization failures can still prevent delivery. Background reply notifications are best-effort; device-specific acceptance remains future work.
- Validation: Android build, instrumentation, offline/reconnect tests, duplicate-delivery tests, and device acceptance remain NOT RUN until all roadmap implementation is complete.

- New DW replies trigger a generic local notification after the app obtains Android 13+ notification permission. Notification text does not expose message contents; existing history polling/WebSocket refresh remains the source of the message body.
- New outbox work is appended behind an active unique WorkManager chain, preventing a message enqueued during an existing flush from being stranded when that flush completes. Permanent 4xx responses other than HTTP 429 fail the worker for owner intervention; rate limits, server errors, and transport failures use backoff retry.


## Background inbox synchronization

- An authenticated session schedules a unique, network-constrained periodic inbox worker at Android's minimum periodic interval (15 minutes). Logout cancels that periodic work; it does not change server-side credentials or revoke the owner token.
- The worker reads only the configured gateway origin and the locally encrypted owner token. It advances a monotonic local message cursor after a successful bounded history fetch. Foreground startup loads the newest 500 messages through the gateway's reverse `before` cursor, then establishes/updates the local cursor so older mailbox history is not replayed as new notifications.
- The first successful foreground history load establishes a notification baseline. Gateway `created_at` is Unix epoch seconds; the worker normalizes that value before comparing it with the local millisecond baseline. Older messages are not surfaced as new-reply notifications. New replies are reported with generic notification text; message bodies are never included in notifications.
- The periodic worker is scheduled only while the activity is stopped and canceled when it returns to the foreground or the owner logs out. Notifications are best-effort and depend on Android notification permission, network availability, WorkManager scheduling, and OEM background limits. This is not a real-time delivery guarantee.
- Instrumentation coverage verifies encrypted outbox persistence across store recreation, absence of plaintext in preferences, preservation of unreadable ciphertext, token vault encrypt/load/clear behavior, monotonic cursor persistence, and suppression of historical notifications.
- Emulator instrumentation and physical-device acceptance remain pending the consolidated final campaign. No owner-device behavior is claimed from source changes alone.
