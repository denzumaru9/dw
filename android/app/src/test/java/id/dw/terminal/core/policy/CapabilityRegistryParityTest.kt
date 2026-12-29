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
    fun capabilityRegistryRejectsMalformedMetadata() {
        assertFalse(runCatching {
            CapabilityRegistry(listOf(CapabilityDescriptor(
                "test.capability", setOf("read"), true, id.dw.terminal.core.contracts.TaskRisk.LOW,
                domain = "Invalid Domain"
            )))
        }.isSuccess)
    }
}
