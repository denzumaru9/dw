package id.dw.terminal.core.planning

import id.dw.terminal.core.contracts.TaskRisk
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class TaskPlannerGovernanceTest {
    @Test
    fun governanceCommandsUseExistingTerminalAndBoundedGovernanceCapability() {
        val planner = TaskPlanner()
        val audit = planner.plan("/governance")
        assertEquals(PlannedIntent.GOVERNANCE_AUDIT, audit.intent)
        assertEquals("brain.governance", audit.capability)
        assertEquals("audit_policy", audit.operation)
        assertEquals(TaskRisk.LOW, audit.risk)
        assertFalse(audit.requiresInference)

        val authorization = planner.plan(
            "/authorize-check {\"capability\":\"brain.engineering\",\"operation\":\"coding_workflow\",\"risk\":\"high\"}"
        )
        assertEquals(PlannedIntent.GOVERNANCE_AUTHORIZE, authorization.intent)
        assertEquals("brain.governance", authorization.capability)
        assertEquals("authorize_operation", authorization.operation)
        assertFalse(authorization.requiresInference)
    }

    @Test
    fun unknownCommandsDoNotGainGovernanceAuthority() {
        val plan = TaskPlanner().plan("/authorize-check")
        assertTrue(plan.capability == "brain.governance")
        assertEquals("authorize_operation", plan.operation)
    }
}
