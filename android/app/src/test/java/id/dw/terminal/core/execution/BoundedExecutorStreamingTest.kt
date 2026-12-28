package id.dw.terminal.core.execution

import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BoundedExecutorStreamingTest {
    @Test
    fun forwardsOutputFragmentsWithoutChangingVerifiedFinalOutput() = runBlocking {
        val executor = BoundedExecutor(PolicyGate(CapabilityRegistry.phoneCoreDefaults()))
        val fragments = mutableListOf<String>()
        executor.bind("inference.local", "generate") { _, _, emit ->
            emit("DW ")
            emit("sedang")
            emit(" menjawab")
            "DW sedang menjawab"
        }

        val result = executor.execute(
            taskId = "streaming-fixture",
            capability = "inference.local",
            operation = "generate",
            input = "prompt",
            risk = TaskRisk.NORMAL,
            onOutputDelta = { fragment -> fragments += fragment }
        )

        assertTrue(result.completed)
        assertEquals("DW sedang menjawab", result.output)
        assertEquals(listOf("DW ", "sedang", " menjawab"), fragments)
    }
}
