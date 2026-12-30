package id.dw.terminal.core.policy

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CapabilityRegistryParityTest {
    @Test
    fun everyRegisteredCapabilityHasVersionedDomainMetadata() {
        val descriptors = CapabilityRegistry.phoneCoreDefaults().all()
        assertTrue(descriptors.isNotEmpty())
        descriptors.forEach { descriptor ->
            assertTrue(descriptor.domain.isNotBlank())
            assertTrue(descriptor.version.matches(Regex("[0-9]+\\.[0-9]+\\.[0-9]+")))
            assertTrue(descriptor.description.isNotBlank())
            assertTrue(descriptor.operations.isNotEmpty())
        }
        val github = descriptors.single { it.name == "github.readonly" }
        assertEquals("github", github.domain)
        assertFalse(github.availableOffline)
        assertEquals(setOf("inspect_public_repo", "read_public_file"), github.operations)
    }

    @Test
    fun phoneFirstBackupWorkspaceAsrAndDiagnosticsOperationsAreGovernedOffline() {
        val gate = PolicyGate(CapabilityRegistry.phoneCoreDefaults())
        val operations = listOf(
            "memory.backup" to "export_encrypted",
            "memory.backup" to "restore_encrypted",
            "memory.backup" to "quarantine_conflicts",
            "memory.backup" to "list_quarantine",
            "workspace.owner" to "grant_exact_document",
            "workspace.owner" to "grant_repository_root",
            "workspace.owner" to "recover_grants",
            "workspace.owner" to "read_exact_document",
            "workspace.owner" to "read_repository_tree",
            "workspace.owner" to "revoke_grants",
            "media.offline_asr" to "transcribe_on_device",
            "diagnostics.client" to "record_bug",
            "diagnostics.client" to "read_activity_log",
            "diagnostics.client" to "record_conversation_activity"
        )
        operations.forEach { (capability, operation) ->
            val risk = if (capability == "diagnostics.client")
                id.dw.terminal.core.contracts.TaskRisk.LOW
            else id.dw.terminal.core.contracts.TaskRisk.NORMAL
            val decision = gate.authorize(
                "test-task", capability, operation, risk,
                offline = true, estimatedCostMicros = 0L
            )
            assertTrue("$capability/$operation denied: ${decision.reason}", decision.allowed)
        }
        assertFalse(gate.authorize(
            "test-task", "workspace.owner", "write_any_path",
            id.dw.terminal.core.contracts.TaskRisk.NORMAL, offline = true
        ).allowed)
    }

    @Test
    fun capabilityRegistryRejectsMalformedMetadata() {
        assertFalse(runCatching {
            CapabilityRegistry(listOf(CapabilityDescriptor(
                "test.capability", setOf("read"), true, id.dw.terminal.core.contracts.TaskRisk.LOW,
                domain = "Invalid Domain"
            )))
        }.isSuccess)
    }
    @Test
    fun governanceAuditExposesPolicyAndAuthorizationQueriesWithoutExecutingOperations() {
        val inventory = PhoneCoreGovernance.auditPolicy()
        assertTrue(inventory.any { it.name == "brain.governance" &&
            it.operations.containsAll(setOf("audit_policy", "authorize_operation")) })

        val allowed = PhoneCoreGovernance.authorizeOperation(
            capability = "brain.coordinator",
            operation = "observe",
            risk = id.dw.terminal.core.contracts.TaskRisk.LOW
        )
        assertTrue(allowed.allowed)

        val elevated = PhoneCoreGovernance.authorizeOperation(
            capability = "brain.engineering",
            operation = "coding_workflow",
            risk = id.dw.terminal.core.contracts.TaskRisk.HIGH,
            approvalReference = "unverified-reference"
        )
        assertFalse(elevated.allowed)

        val paid = PhoneCoreGovernance.authorizeOperation(
            capability = "brain.coordinator",
            operation = "observe",
            risk = id.dw.terminal.core.contracts.TaskRisk.LOW,
            estimatedCostMicros = 1
        )
        assertFalse(paid.allowed)
    }

    @Test
    fun learningEvaluationIsAnExplicitOfflineGovernedOperation() {
        val descriptor = CapabilityRegistry.phoneCoreDefaults().all().single { it.name == "brain.learning" }
        assertTrue(descriptor.operations.contains("evaluate_candidate"))
        val decision = PolicyGate(CapabilityRegistry.phoneCoreDefaults()).authorize(
            taskId = "learning-evaluation-test",
            capability = "brain.learning",
            operation = "evaluate_candidate",
            risk = id.dw.terminal.core.contracts.TaskRisk.NORMAL,
            offline = true,
            estimatedCostMicros = 0
        )
        assertTrue(decision.allowed)
    }

}
