package id.dw.terminal.core.execution

import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BoundedExecutorHealthReportTest {
    @Test
    fun healthReportDistinguishesBoundAndUnboundRegisteredOperations() {
        val executor = BoundedExecutor(PolicyGate(CapabilityRegistry.phoneCoreDefaults()))
        executor.bind("core.status", "read") { _, _, _ -> "ok" }

        val report = executor.healthReport()

        assertTrue(report.contains("capability=core.status"))
        assertTrue(report.contains("bound=read"))
        assertTrue(report.contains("healthy=true"))
        assertTrue(report.contains("capability=brain.conversation"))
        assertTrue(report.contains("unbound=reply,summarize_actions"))
        assertFalse(report.contains("capability=brain.conversation offline=true bound=reply,summarize_actions"))
    }
}
