package id.dw.terminal.core.operational

import org.json.JSONObject
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.Base64

/** Public GitHub GET-only adapter. It never accepts credentials or follows redirects. */
class GitHubReadOnlyAdapter(
    private val connectionFactory: (URL) -> HttpURLConnection = { it.openConnection() as HttpURLConnection }
) {
    data class RepositoryRef(val owner: String, val name: String) {
        val slug: String get() = "$owner/$name"
    }

    fun inspectPublicRepository(raw: String): String {
        val ref = parseRepository(raw)
        val root = getJson("https://api.github.com/repos/${ref.owner}/${ref.name}")
        require(!root.optBoolean("private", true)) { "Private repositories are not accessible through the public adapter." }
        return buildString {
            append("status=PASS mode=public_read_only\n")
            append("repository=").append(root.optString("full_name", ref.slug)).append('\n')
            append("default_branch=").append(root.optString("default_branch", "unknown")).append('\n')
            append("html_url=").append(root.optString("html_url", "https://github.com/${ref.slug}")).append('\n')
            append("private=false\n")
            append("permissions=GET_ONLY; no token; no write endpoints\n")
        }.take(MAX_OUTPUT_CHARS)
    }

    fun readPublicFile(rawRepository: String, rawPath: String): String {
        val ref = parseRepository(rawRepository)
        val path = validatePath(rawPath)
        val encodedPath = path.split('/').joinToString("/") { URLEncoder.encode(it, "UTF-8").replace("+", "%20") }
        val root = getJson("https://api.github.com/repos/${ref.owner}/${ref.name}/contents/$encodedPath")
        require(root.optString("type") == "file") { "Only individual repository files are supported." }
        val size = root.optLong("size", -1)
        require(size in 0..MAX_FILE_BYTES.toLong()) { "GitHub file exceeds the 64 KB read limit." }
        require(root.optString("encoding") == "base64") { "GitHub did not return a supported base64 file." }
        val encoded = root.optString("content").filterNot(Char::isWhitespace)
        val bytes = Base64.getDecoder().decode(encoded)
        require(bytes.size <= MAX_FILE_BYTES) { "Decoded GitHub file exceeds the 64 KB read limit." }
        val content = String(bytes, Charsets.UTF_8)
        return buildString {
            append("status=PASS mode=public_read_only\n")
            append("repository=").append(ref.slug).append('\n')
            append("path=").append(path).append('\n')
            append("sha=").append(root.optString("sha")).append('\n')
            append("content_begin\n").append(content).append("\ncontent_end\n")
            append("authority=GET_ONLY; no credentials; no repository writes\n")
        }.take(MAX_OUTPUT_CHARS)
    }

    private fun getJson(address: String): JSONObject {
        val connection = connectionFactory(URL(address))
        try {
            connection.requestMethod = "GET"
            connection.instanceFollowRedirects = false
            connection.connectTimeout = CONNECT_TIMEOUT_MS
            connection.readTimeout = READ_TIMEOUT_MS
            connection.setRequestProperty("Accept", "application/vnd.github+json")
            connection.setRequestProperty("X-GitHub-Api-Version", "2022-11-28")
            connection.setRequestProperty("User-Agent", "DW-Android-ReadOnly")
            val status = connection.responseCode
            require(status == HttpURLConnection.HTTP_OK) {
                when (status) {
                    301, 302, 307, 308 -> "GitHub redirect rejected; repository URL must remain on api.github.com."
                    403, 429 -> "GitHub rate limit or public API access restriction."
                    404 -> "Public GitHub repository or file was not found."
                    else -> "GitHub public read failed with HTTP $status."
                }
            }
            val stream = connection.inputStream
            val bytes = stream.use { input ->
                val output = ByteArrayOutputStream()
                val buffer = ByteArray(4096)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    require(output.size() + count <= MAX_RESPONSE_BYTES) { "GitHub response exceeds the 256 KB limit." }
                    output.write(buffer, 0, count)
                }
                output.toByteArray()
            }
            return JSONObject(String(bytes, Charsets.UTF_8))
        } finally {
            connection.disconnect()
        }
    }

    companion object {
        const val MAX_FILE_BYTES = 64 * 1024
        private const val MAX_RESPONSE_BYTES = 256 * 1024
        private const val MAX_OUTPUT_CHARS = 12_000
        private const val CONNECT_TIMEOUT_MS = 5_000
        private const val READ_TIMEOUT_MS = 8_000

        fun parseRepository(raw: String): RepositoryRef {
            val value = raw.trim().removePrefix("https://github.com/").trimEnd('/')
            require(value.matches(Regex("[A-Za-z0-9_.-]{1,39}/[A-Za-z0-9_.-]{1,100}"))) {
                "Use a public GitHub repository as owner/name."
            }
            val (owner, name) = value.split('/', limit = 2)
            require(owner !in setOf(".", "..") && name !in setOf(".", "..")) { "Invalid repository path." }
            return RepositoryRef(owner, name)
        }

        fun validatePath(raw: String): String {
            val path = raw.trim()
            require(path.isNotBlank() && path.length <= 240 && !path.startsWith('/') && '\\' !in path && '\u0000' !in path) {
                "Repository file path is invalid."
            }
            require(path.split('/').none { it.isBlank() || it == "." || it == ".." }) {
                "Repository file path cannot contain traversal."
            }
            require(path.split('/').none { it.lowercase() in setOf("secrets", "credentials", ".github", "deployment", "production", "auth") }) {
                "Sensitive operational paths are excluded from the public phone adapter."
            }
            require(!path.substringAfterLast('/').lowercase().contains("secret") &&
                !path.substringAfterLast('/').lowercase().contains("token")) {
                "Sensitive file names are excluded."
            }
            return path
        }
    }
}
