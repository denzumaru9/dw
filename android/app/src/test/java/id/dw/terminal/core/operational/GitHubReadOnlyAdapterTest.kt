package id.dw.terminal.core.operational

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.InputStream
import java.net.HttpURLConnection
import java.net.URL
import java.util.Base64

class GitHubReadOnlyAdapterTest {
    private class FakeConnection(
        url: URL,
        private val status: Int,
        private val body: String
    ) : HttpURLConnection(url) {
        override fun disconnect() {}
        override fun usingProxy(): Boolean = false
        override fun connect() { connected = true }
        override fun getResponseCode(): Int = status
        override fun getInputStream(): InputStream = ByteArrayInputStream(body.toByteArray(Charsets.UTF_8))
    }

    @Test
    fun acceptsPublicRepositoryReferencesOnly() {
        assertEquals("denzumaru9/dw", GitHubReadOnlyAdapter.parseRepository("https://github.com/denzumaru9/dw").slug)
        assertFalse(runCatching { GitHubReadOnlyAdapter.parseRepository("https://evil.example/owner/repo") }.isSuccess)
        assertFalse(runCatching { GitHubReadOnlyAdapter.parseRepository("owner/repo/../../private") }.isSuccess)
    }

    @Test
    fun rejectsTraversalAndSensitivePaths() {
        assertEquals("docs/README.md", GitHubReadOnlyAdapter.validatePath("docs/README.md"))
        assertFalse(runCatching { GitHubReadOnlyAdapter.validatePath("../../.env") }.isSuccess)
        assertFalse(runCatching { GitHubReadOnlyAdapter.validatePath(".github/workflows/deploy.yml") }.isSuccess)
        assertFalse(runCatching { GitHubReadOnlyAdapter.validatePath("src/api_token.kt") }.isSuccess)
    }

    @Test
    fun performsPublicRepositoryGetWithoutRedirectOrCredentials() {
        val connection = FakeConnection(
            URL("https://api.github.com/repos/denzumaru9/dw"),
            200,
            """{"full_name":"denzumaru9/dw","default_branch":"main","html_url":"https://github.com/denzumaru9/dw","private":false}"""
        )
        val result = GitHubReadOnlyAdapter { connection }.inspectPublicRepository("denzumaru9/dw")
        assertTrue(result.contains("repository=denzumaru9/dw"))
        assertTrue(result.contains("permissions=GET_ONLY"))
        assertEquals("GET", connection.requestMethod)
        assertFalse(connection.instanceFollowRedirects)
        assertEquals("application/vnd.github+json", connection.getRequestProperty("Accept"))
        assertEquals(null, connection.getRequestProperty("Authorization"))
    }

    @Test
    fun readsBoundedPublicFileAndRejectsRedirect() {
        val encoded = Base64.getEncoder().encodeToString("fun main() = Unit".toByteArray())
        val connection = FakeConnection(
            URL("https://api.github.com/repos/denzumaru9/dw/contents/src/Main.kt"),
            200,
            """{"type":"file","size":17,"encoding":"base64","content":"$encoded","sha":"abc123"}"""
        )
        val result = GitHubReadOnlyAdapter { connection }.readPublicFile("denzumaru9/dw", "src/Main.kt")
        assertTrue(result.contains("fun main() = Unit"))
        assertTrue(result.contains("authority=GET_ONLY"))
        assertEquals("GET", connection.requestMethod)
        val redirect = FakeConnection(URL("https://api.github.com/repos/owner/repo"), 302, "{}")
        assertFalse(runCatching { GitHubReadOnlyAdapter { redirect }.inspectPublicRepository("owner/repo") }.isSuccess)
    }
}
