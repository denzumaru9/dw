package id.dw.terminal.core.brain

import id.dw.terminal.core.policy.CapabilityRegistry
import org.junit.Assert.*
import org.junit.Test

class UnifiedBrainCapabilityCoverageTest {
    @Test fun everyMappedPythonOperationExistsInAndroidRegistry() {
        val findings = UnifiedBrainCapabilityCoverage.audit(CapabilityRegistry.phoneCoreDefaults().all())
        val mapped = findings.filter { it.state == PythonParityState.MAPPED }
        assertTrue(mapped.isNotEmpty())
        assertTrue(findings.none { it.state == PythonParityState.MAPPED && (it.missingCapability != null || it.missingOperations.isNotEmpty()) })
    }

    @Test fun intentionallyUnmappedPythonModulesAreExplicit() {
        assertTrue(UnifiedBrainCapabilityCoverage.contracts.any {
            it.androidCapability == null && it.state in setOf(
                PythonParityState.PARTIAL,
                PythonParityState.PLATFORM_SPECIFIC,
                PythonParityState.UNAVAILABLE
            ) && it.gap.isNotBlank()
        })
    }

    @Test fun everyPartialParityFindingCarriesAnExplicitGap() {
        val findings = UnifiedBrainCapabilityCoverage.audit(CapabilityRegistry.phoneCoreDefaults().all())
        assertTrue(findings.filter { it.state != PythonParityState.MAPPED }.all { it.gap.isNotBlank() })
    }

    @Test fun newPhoneFirstAdaptersHaveCompleteGovernanceOperationMappings() {
        val findings = UnifiedBrainCapabilityCoverage.audit(CapabilityRegistry.phoneCoreDefaults().all())
        val modules = findings.associateBy { it.module }
        listOf(
            "dw_engine.safe_bootstrap",
            "dw_engine.knowledge_backup",
            "dw_engine.media",
            "dw_engine.diagnostics"
        ).forEach { module ->
            val finding = modules.getValue(module)
            assertNull(finding.missingCapability)
            assertTrue("Missing operations for $module: ${finding.missingOperations}", finding.missingOperations.isEmpty())
        }
    }

    @Test fun oneAndroidOperationHasAtMostOnePythonModuleOwner() {
        assertTrue(UnifiedBrainCapabilityCoverage.validateNoDuplicateOperationOwnership())
    }

    @Test fun gapsRemainExplicitRatherThanBeingReportedAsFullParity() {
        assertTrue(UnifiedBrainCapabilityCoverage.contracts.any { it.pythonModule == "dw_engine.media" && it.state == PythonParityState.PARTIAL })
        assertTrue(UnifiedBrainCapabilityCoverage.contracts.any { it.pythonModule == "dw_engine.learning" && it.gap.isNotBlank() })
    }
}
