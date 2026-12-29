package id.dw.terminal.core

import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.CapabilityDescriptor
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.OwnerApprovalVerifier
import id.dw.terminal.core.policy.PolicyGate
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OfflineOwnerPolicyTest {
    private val registry = CapabilityRegistry(
        listOf(
            CapabilityDescriptor("safe.read", setOf("read"), true, TaskRisk.LOW),
            CapabilityDescriptor("owner.control", setOf("apply"), true, TaskRisk.CRITICAL)
        )
    )

    @Test
    fun highRiskIsDeniedWhenNoOwnerApprovalVerifierIsConfigured() {
        val gate = PolicyGate(registry)
        val decision = gate.authorize(
            taskId = "task-1",
            capability = "owner.control",
            operation = "apply",
            risk = TaskRisk.CRITICAL,
            offline = true,
            approvalReference = "untrusted-reference"
        )
        assertFalse(decision.allowed)
        assertTrue(decision.reason.contains("Owner approval"))
    }

    @Test
    fun highRiskRequiresTaskBoundExplicitOwnerApproval() {
        val verifier = OwnerApprovalVerifier { taskId, reference ->
            taskId == "task-1" && reference == "owner-confirmed-reference"
        }
        val gate = PolicyGate(registry, verifier)
        assertFalse(
            gate.authorize(
                "task-1", "owner.control", "apply", TaskRisk.CRITICAL, true,
                approvalReference = "wrong-reference"
            ).allowed
        )
        assertFalse(
            gate.authorize(
                "task-2", "owner.control", "apply", TaskRisk.CRITICAL, true,
                approvalReference = "owner-confirmed-reference"
            ).allowed
        )
        assertTrue(
            gate.authorize(
                "task-1", "owner.control", "apply", TaskRisk.CRITICAL, true,
                approvalReference = "owner-confirmed-reference"
            ).allowed
        )
    }

    @Test
    fun phoneCoreDefaultRegistryContainsNoHighRiskCapabilities() {
        assertTrue(
            CapabilityRegistry.phoneCoreDefaults().all().all {
                it.maximumRisk == TaskRisk.LOW || it.maximumRisk == TaskRisk.NORMAL
            }
        )
    }

    @Test
    fun offlineAndZeroCostRestrictionsRemainMandatory() {
        val gate = PolicyGate(registry)
        assertTrue(gate.authorize("task-1", "safe.read", "read", TaskRisk.LOW, true).allowed)
        assertFalse(
            gate.authorize(
                "task-1", "safe.read", "read", TaskRisk.LOW, true,
                estimatedCostMicros = 1
            ).allowed
        )
        assertFalse(gate.authorize("task-1", "unknown", "read", TaskRisk.LOW, true).allowed)
    }
}
