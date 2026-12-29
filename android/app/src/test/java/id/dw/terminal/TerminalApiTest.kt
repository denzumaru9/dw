package id.dw.terminal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class TerminalApiTest {
    @Test
    fun configuredOriginMatchesTheDeployedCloudflareWorker() {
        assertEquals(
            "https://dw-memory-worker.denzumaru.workers.dev",
            DW_TERMINAL_ORIGIN
        )
        TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32))
    }

    @Test
    fun rejectsNonHttpsGatewayOrigins() {
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi("http://dw-memory-worker.denzumaru.workers.dev", "x".repeat(32))
        }
    }

    @Test
    fun rejectsGatewayPathsQueriesAndCredentialsInBaseUrl() {
        val token = "x".repeat(32)
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi("https://dw-memory-worker.denzumaru.workers.dev/v1", token)
        }
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi("https://dw-memory-worker.denzumaru.workers.dev?debug=1", token)
        }
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi("https://user@dw-memory-worker.denzumaru.workers.dev", token)
        }
    }

    @Test
    fun rejectsInvalidClaimLimitsBeforeNetworkAccess() {
        val api = TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32))
        assertThrows(IllegalArgumentException::class.java) { api.claim(0) }
        assertThrows(IllegalArgumentException::class.java) { api.claim(11) }
    }

    @Test
    fun rejectsInvalidRepliesBeforeNetworkAccess() {
        val api = TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32))
        assertThrows(IllegalArgumentException::class.java) { api.reply(0, "hello") }
        assertThrows(IllegalArgumentException::class.java) { api.reply(1, " ") }
        assertThrows(IllegalArgumentException::class.java) { api.reply(1, "x".repeat(4001)) }
    }

    @Test
    fun rejectsShortOwnerTokensBeforeNetworkAccess() {
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi(DW_TERMINAL_ORIGIN, "too-short")
        }
    }

    @Test
    fun acceptsOnlyBoundedInstallationIdentifiersForScopedCredentials() {
        TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32), "dw-android-00000000-0000-4000-8000-000000000001")
        assertThrows(IllegalArgumentException::class.java) {
            TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32), "../other-owner")
        }
    }

    @Test
    fun memorySyncClientRejectsUnboundedPagesAndEmptyUploadsBeforeNetwork() {
        val api = TerminalApi(DW_TERMINAL_ORIGIN, "x".repeat(32), "dw-android-00000000-0000-4000-8000-000000000001")
        assertThrows(IllegalArgumentException::class.java) { api.fetchMemoryEvents(-1) }
        assertThrows(IllegalArgumentException::class.java) { api.fetchMemoryEvents(0, 51) }
        assertThrows(IllegalArgumentException::class.java) { api.uploadMemoryEvents(org.json.JSONArray()) }
    }
}
