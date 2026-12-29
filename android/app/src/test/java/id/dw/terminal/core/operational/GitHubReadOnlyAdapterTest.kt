package id.dw.terminal.core.operational

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Test

class GitHubReadOnlyAdapterTest {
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
}
