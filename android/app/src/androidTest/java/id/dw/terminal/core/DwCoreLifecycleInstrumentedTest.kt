package id.dw.terminal.core

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import id.dw.terminal.OfflineOwnerSession
import id.dw.terminal.TokenVault
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DwCoreLifecycleInstrumentedTest {
    @Test
    fun ownerAuthenticatedOfflineRequestRunsCoreBrainLifecycleAndPersistsControlCycle() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val secure = context.getSharedPreferences("dw_terminal_secure", Context.MODE_PRIVATE)
        TokenVault.save(context, "owner-token-for-core-cycle-instrumentation-0123456789")
        secure.edit().putLong("owner_authenticated_at", System.currentTimeMillis()).commit()

        var runtime: DwCoreRuntime? = null
        try {
            runtime = DwCoreRuntime(context)
            val lifecycle = mutableListOf<String>()
            val reply = runBlocking {
                runtime!!.submit("/brain-cycle", {}, lifecycle::add)
            }
            assertEquals("COMPLETED", reply.state)
            assertTrue(reply.assistantText.contains("DW Brain global control cycle"))
            assertTrue(Regex("status=(ready|blocked|needs_owner|complete)").containsMatchIn(reply.assistantText))
            assertTrue(reply.assistantText.contains("objectives="))
            assertTrue(reply.assistantText.contains("execution_started=false"))
            assertTrue(lifecycle.any { it.startsWith("TASK_CREATED") })
            assertTrue(lifecycle.any { it.startsWith("TASK_STARTED") })
            assertTrue(lifecycle.any { it.startsWith("TASK_COMPLETED") })

            val algorithmRequest = """
                /algorithm-verify function:solve
                === CANDIDATE ===
                function solve(input) { return input + 1; }
                === CASES ===
                [{"input":1,"expected":2},{"input":7,"expected":8}]
            """.trimIndent()
            val algorithmReply = runBlocking { runtime!!.submit(algorithmRequest) }
            assertEquals("COMPLETED", algorithmReply.state)
            assertTrue(algorithmReply.assistantText.contains("\"status\":\"PASS\""))
            assertTrue(algorithmReply.assistantText.contains("\"passed\":2"))

            val rememberReply = runBlocking {
                runtime!!.submit("/remember Phase7 acceptance memory: sandbox verification and Brain Core cycle persisted locally.")
            }
            assertEquals("COMPLETED", rememberReply.state)
            val recallReply = runBlocking { runtime!!.submit("/recall Phase7 acceptance memory") }
            assertEquals("COMPLETED", recallReply.state)
            assertTrue(recallReply.assistantText.contains("sandbox verification and Brain Core cycle"))

            runtime!!.close()
            runtime = DwCoreRuntime(context)
            val reopenedRecall = runBlocking { runtime!!.submit("/recall Phase7 acceptance memory") }
            assertEquals("COMPLETED", reopenedRecall.state)
            assertTrue(reopenedRecall.assistantText.contains("sandbox verification and Brain Core cycle"))

            val diagnostics = runtime!!.diagnostics()
            assertEquals("ok", diagnostics.databaseIntegrity.lowercase())
            assertTrue(diagnostics.eventCount >= 7)
            assertTrue(diagnostics.brainObjectiveCount >= 1)
            assertTrue(diagnostics.brainAcceptedObjectiveCount >= 1)
        } finally {
            runtime?.close()
            TokenVault.clear(context)
            secure.edit().remove("owner_authenticated_at").commit()
        }
    }
}
