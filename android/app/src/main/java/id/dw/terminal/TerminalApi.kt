package id.dw.terminal

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.crypto.Mac
import javax.crypto.spec.SecretKeySpec

internal const val DW_TERMINAL_ORIGIN = "https://dw-memory-worker.denzumaru.workers.dev"

internal class TerminalHttpException(
    val statusCode: Int,
    message: String
) : IllegalStateException(message)

internal data class TerminalMessage(
    val id: Long,
    val direction: String,
    val text: String,
    val createdAt: String
)

internal class TerminalApi(
    baseUrl: String,
    private val token: String,
    private val installationIdOverride: String? = null
) {
    private val webSocketClient = OkHttpClient.Builder()
        .pingInterval(25, TimeUnit.SECONDS)
        .build()
    private val origin: String
    private val installationId = "dw-owner"
    private val signingInstallationId = installationIdOverride ?: installationId
    private val keyId = "installation-v1"

    init {
        val parsed = URI(baseUrl.trim().trimEnd('/'))
        require(parsed.scheme == "https") { "DW Terminal requires an HTTPS URL." }
        require(
            !parsed.host.isNullOrBlank() &&
                parsed.userInfo == null &&
                parsed.fragment == null &&
                parsed.query == null &&
                (parsed.path.isNullOrBlank() || parsed.path == "/")
        ) {
            "Enter only the HTTPS origin, without credentials, path, query, or fragment."
        }
        origin = parsed.toString().trimEnd('/')
        require(token.toByteArray(Charsets.UTF_8).size >= 32) { "Owner token is invalid." }
        require(signingInstallationId.matches(Regex("[A-Za-z0-9_-]{1,96}"))) { "Installation id is invalid." }
    }

    /** Enrolls one additional device under the currently authenticated Owner identity. */
    fun enrollMemoryInstallation(): MemoryInstallationCredential {
        val response = request(
            "POST",
            "/v1/installations/enroll",
            JSONObject().put("purpose", "android_memory_sync_v1").toString()
        )
        val credential = MemoryInstallationCredential(
            installationId = response.getString("installation_id"),
            token = response.getString("installation_token")
        )
        require(credential.installationId.matches(Regex("dw-android-[0-9a-f-]{36}")))
        require(credential.token.matches(Regex("[A-Za-z0-9_-]{40,48}")))
        require(response.getString("key_id") == keyId)
        require(response.getString("credential_delivery") == "one_time")
        return credential
    }

    /** Revoke a different per-device installation under the authenticated Owner identity. */
    fun revokeMemoryInstallation(installationId: String) {
        require(installationId.matches(Regex("dw-android-[0-9a-f-]{36}"))) {
            "Memory installation id is invalid."
        }
        val response = request(
            "POST",
            "/v1/installations/revoke",
            JSONObject().put("installation_id", installationId).toString()
        )
        require(response.getString("installation_id") == installationId)
        require(response.getString("status") == "revoked")
    }
    fun send(text: String, messageId: String = UUID.randomUUID().toString()): TerminalMessage {
        require(text.isNotBlank() && text.length <= 4000) { "Message must contain 1..4000 characters." }
        require(
            messageId.length in 1..80 &&
                messageId.all { it.isLetterOrDigit() || it in "._:-" }
        ) { "Message id is invalid." }
        val payload = JSONObject()
            .put("message_id", messageId)
            .put("text", text)
        val response = request("POST", "/v1/terminal/messages", payload.toString())
        return parseMessage(response.getJSONObject("message"))
    }

    /** Fetch bounded, source-attributed public research through the authenticated DW Worker. */
    fun research(query: String): List<String> {
        val normalized = query.trim()
        require(normalized.length in 3..160) { "Kueri internet harus berisi 3..160 karakter." }
        val encoded = java.net.URLEncoder.encode(normalized, "UTF-8")
        val response = request("GET", "/v1/research/search?q=$encoded&limit=3")
        val items = response.getJSONArray("results")
        val sourceMode = response.optString("source", "internet")
        return (0 until minOf(items.length(), 3)).mapNotNull { index ->
            val item = items.optJSONObject(index) ?: return@mapNotNull null
            val title = item.optString("title").take(200)
            val extract = item.optString("extract").take(1200)
            val source = item.optString("source", "Wikipedia").take(40)
            val url = item.optString("url")
            if (title.isBlank() || extract.isBlank() || !url.startsWith("https://en.wikipedia.org/")) {
                return@mapNotNull null
            }
            "[INTERNET SOURCE: $source; cache=$sourceMode; title=$title; url=$url]\\n$extract"
        }
    }

    fun connect(listener: WebSocketListener): WebSocket {
        val path = "/v1/terminal/stream"
        val timestamp = (System.currentTimeMillis() / 1000L).toString()
        val nonce = UUID.randomUUID().toString()
        val digest = sha256(ByteArray(0))
        val canonical = listOf("GET", path, timestamp, nonce, digest, signingInstallationId, keyId)
            .joinToString("\n")
        val signature = hmacSha256(
            token.toByteArray(Charsets.UTF_8),
            canonical.toByteArray(Charsets.UTF_8)
        )
        val socketUrl = origin.replaceFirst("https://", "wss://") + path
        val request = Request.Builder()
            .url(socketUrl)
            .header("Authorization", "Bearer $token")
            .header("Accept", "application/json")
            .header("X-DW-Installation-Id", signingInstallationId)
            .header("X-DW-Gateway-Timestamp", timestamp)
            .header("X-DW-Gateway-Nonce", nonce)
            .header("X-DW-Body-Sha256", digest)
            .header("X-DW-Gateway-Key-Id", keyId)
            .header("X-DW-Gateway-Signature", signature)
            .build()
        return webSocketClient.newWebSocket(request, listener)
    }

    /** Claim a bounded batch of owner messages for this installation. */
    fun claim(limit: Int = 1): List<TerminalMessage> {
        require(limit in 1..10) { "Claim limit must be 1..10." }
        val payload = JSONObject().put("limit", limit)
        val response = request("POST", "/v1/terminal/runner/claim", payload.toString())
        val items = response.getJSONArray("messages")
        return (0 until items.length()).map { parseMessage(items.getJSONObject(it)) }
    }

    /** Publish an idempotent reply for a message claimed by this installation. */
    fun reply(messageId: Long, text: String): TerminalMessage {
        require(messageId > 0) { "Message id must be positive." }
        require(text.isNotBlank() && text.length <= 4000) {
            "Reply must contain 1..4000 characters."
        }
        val payload = JSONObject()
            .put("message_id", messageId)
            .put("text", text)
        val response = request("POST", "/v1/terminal/runner/reply", payload.toString())
        return parseMessage(response.getJSONObject("message"))
    }

    fun inbox(after: Long): List<TerminalMessage> {
        val messages = mutableListOf<TerminalMessage>()
        var cursor = after
        // The UI retains at most 500 rows. Walk the authenticated cursor in
        // bounded 50-row pages so reconnect/startup does not silently skip
        // messages when the mailbox contains more than one page.
        repeat(10) {
            val response = request("GET", "/v1/terminal/history?after=$cursor&limit=50")
            val items = response.getJSONArray("messages")
            val page = (0 until items.length()).map { parseMessage(items.getJSONObject(it)) }
            require(response.has("next_cursor")) {
                "DW Terminal omitted the history cursor."
            }
            val nextCursor = response.getLong("next_cursor")
            if (page.isEmpty()) {
                require(nextCursor == cursor) {
                    "DW Terminal returned an invalid empty-page cursor."
                }
                return messages
            }
            require(page.all { it.id > cursor } && page.zipWithNext().all { (a, b) -> b.id > a.id }) {
                "DW Terminal returned unordered history messages."
            }
            require(nextCursor > cursor && nextCursor == page.last().id) {
                "DW Terminal returned an invalid history cursor."
            }
            messages += page
            cursor = nextCursor
            if (page.size < 50) return messages
        }
        return messages
    }

    /** Load the newest bounded history window, preserving chronological display order. */
    fun inboxLatest(): List<TerminalMessage> {
        val messages = mutableListOf<TerminalMessage>()
        var before = MAX_SAFE_MESSAGE_ID
        repeat(10) {
            val response = request("GET", "/v1/terminal/history?before=$before&limit=50")
            val items = response.getJSONArray("messages")
            val page = (0 until items.length()).map { parseMessage(items.getJSONObject(it)) }
            require(response.has("next_cursor")) {
                "DW Terminal omitted the history cursor."
            }
            val nextCursor = response.getLong("next_cursor")
            if (page.isEmpty()) {
                require(nextCursor == before) {
                    "DW Terminal returned an invalid empty-page cursor."
                }
                return messages
            }
            require(
                page.all { it.id < before } &&
                    page.zipWithNext().all { (a, b) -> b.id > a.id }
            ) {
                "DW Terminal returned unordered reverse history messages."
            }
            require(nextCursor < before && nextCursor == page.first().id) {
                "DW Terminal returned an invalid reverse history cursor."
            }
            messages.addAll(0, page)
            before = nextCursor
            if (page.size < 50) return messages
        }
        return messages
    }

    // Canonical HMAC fields: method.uppercase(), path, timestamp, nonce, digest, installationId, keyId.
    private fun request(method: String, path: String, body: String? = null): JSONObject {
        val bytes = body?.toByteArray(Charsets.UTF_8) ?: ByteArray(0)
        val timestamp = (System.currentTimeMillis() / 1000L).toString()
        val nonce = UUID.randomUUID().toString()
        val digest = sha256(bytes)
        val canonical = listOf(method.uppercase(), path, timestamp, nonce, digest, signingInstallationId, keyId).joinToString("\n")
        val signature = hmacSha256(token.toByteArray(Charsets.UTF_8), canonical.toByteArray(Charsets.UTF_8))
        val connection = (URL(origin + path).openConnection() as HttpURLConnection).apply {
            requestMethod = method
            connectTimeout = 7000
            readTimeout = 7000
            instanceFollowRedirects = false
            setRequestProperty("Authorization", "Bearer $token")
            setRequestProperty("Accept", "application/json")
            setRequestProperty("X-DW-Installation-Id", installationId)
            setRequestProperty("X-DW-Gateway-Timestamp", timestamp)
            setRequestProperty("X-DW-Gateway-Nonce", nonce)
            setRequestProperty("X-DW-Body-Sha256", digest)
            setRequestProperty("X-DW-Gateway-Key-Id", keyId)
            setRequestProperty("X-DW-Gateway-Signature", signature)
            if (body != null) {
                doOutput = true
                setRequestProperty("Content-Type", "application/json; charset=utf-8")
            }
        }
        try {
            if (body != null) connection.outputStream.use { it.write(bytes) }
            val code = connection.responseCode
            if (code !in 200..299) {
                // Read only a small error prefix and expose allowlisted metadata.
                // Never surface raw provider bodies or response headers to the UI.
                val errorBody = connection.errorStream?.bufferedReader(Charsets.UTF_8)?.use { reader ->
                    val chars = CharArray(4096)
                    val count = reader.read(chars, 0, chars.size)
                    if (count > 0) String(chars, 0, count) else ""
                }.orEmpty()
                val safeCode = runCatching {
                    JSONObject(errorBody).optString("error")
                }.getOrNull()?.takeIf { it.matches(Regex("^[a-z0-9_]{1,64}$")) }
                val requestId = connection.getHeaderField("x-request-id")
                    ?.takeIf { it.matches(Regex("^[A-Fa-f0-9-]{16,64}$")) }
                val diagnostic = listOfNotNull(
                    safeCode,
                    requestId?.let { "request $it" }
                ).joinToString(" · ")
                val suffix = if (diagnostic.isNotEmpty()) " · $diagnostic" else ""
                throw TerminalHttpException(code, "DW Terminal request failed (HTTP $code$suffix).")
            }
            val raw = connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
            return JSONObject(raw)
        } finally {
            connection.disconnect()
        }
    }

    private companion object {
        const val MAX_SAFE_MESSAGE_ID = 9_007_199_254_740_991L
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    private fun hmacSha256(key: ByteArray, value: ByteArray): String {
        val mac = Mac.getInstance("HmacSHA256")
        mac.init(SecretKeySpec(key, "HmacSHA256"))
        return mac.doFinal(value).joinToString("") { "%02x".format(it) }
    }

    private fun parseMessage(value: JSONObject) = TerminalMessage(
        id = value.getLong("id"),
        direction = value.getString("direction"),
        text = value.getString("text"),
        createdAt = value.optString("created_at")
    )
}
