package id.dw.terminal.core.brain

import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.CapabilityDescriptor
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NativeSelfModelTest {
    private val model = NativeSelfModel()
    private val descriptors = listOf(
        CapabilityDescriptor("brain.coordinator", setOf("self_model_report", "health_report"), true, TaskRisk.LOW),
        CapabilityDescriptor("brain.media", setOf("transcribe_audio"), false, TaskRisk.LOW)
    )

    @Test
    fun reportsIdentityAndActualBoundHandlerHealth() {
        val report = model.inspect(
            descriptors = descriptors,
            handlerHealth = "capability=brain.coordinator offline=true bound=health_report,self_model_report unbound= healthy=true\n" +
                "capability=brain.media offline=false bound= unbound=transcribe_audio healthy=false",
            ownerSessionActive = true,
            databaseIntegrity = "ok",
            knowledgeJournalIntegrity = "PASS",
            unresolvedTasks = 0,
            blockedTasks = 0,
            invalidSnapshots = 0,
            keystoreReady = true
        )
        assertTrue(report.readiness.ready)
        assertTrue(report.operations.first { it.operation == "self_model_report" }.healthy)
        assertFalse(report.operations.first { it.operation == "transcribe_audio" }.healthy)
        assertTrue(report.render().contains("Deterministic Worker"))
        assertTrue(report.render().contains("OBSERVE_ONLY"))
    }

    @Test
    fun readinessFailsClosedForMissingOwnerDatabaseSnapshotKeyAndHandler() {
        val report = model.inspect(
            descriptors = descriptors,
            handlerHealth = "capability=brain.coordinator offline=true bound=health_report unbound=self_model_report healthy=false",
            ownerSessionActive = false,
            databaseIntegrity = "corrupt",
            knowledgeJournalIntegrity = "FAILED",
            unresolvedTasks = 2,
            blockedTasks = 1,
            invalidSnapshots = 1,
            keystoreReady = false
        )
        assertFalse(report.readiness.ready)
        assertTrue(report.readiness.blockers.any { it.contains("Owner") })
        assertTrue(report.readiness.blockers.any { it.contains("database") })
        assertTrue(report.readiness.blockers.any { it.contains("Keystore") })
        assertTrue(report.readiness.blockers.any { it.contains("journal") })
        assertTrue(report.readiness.blockers.any { it.contains("self_model_report") })
    }

    @Test
    fun reportNeverClaimsBootstrapMutatedStateOrSubjectiveConsciousness() {
        val report = model.inspect(
            descriptors = descriptors,
            handlerHealth = "",
            ownerSessionActive = true,
            databaseIntegrity = "ok",
            knowledgeJournalIntegrity = "PASS",
            unresolvedTasks = 0,
            blockedTasks = 0,
            invalidSnapshots = 0,
            keystoreReady = true
        ).render()
        assertTrue(report.contains("never resets data"))
        assertTrue(report.contains("not evidence of subjective consciousness"))
    }
}
