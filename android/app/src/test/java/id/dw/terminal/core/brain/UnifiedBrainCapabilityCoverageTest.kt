package id.dw.terminal.core.brain

import id.dw.terminal.core.policy.CapabilityRegistry
import org.junit.Assert.*
import org.junit.Test

class UnifiedBrainCapabilityCoverageTest {
    @Test fun everyMappedPythonOperationExistsInAndroidRegistry() {
        val findings = UnifiedBrainCapabilityCoverage.audit(CapabilityRegistry.phoneCoreDefaults().all())
        val mapped = findings.filter { it.state == PythonParityState.MAPPED }
        assertTrue(mapped.isNotEmpty())
        assertTrue(findings.filter { it.missingCapability != null }.isNotEmpty())
        assertTrue(findings.none { it.state == PythonParityState.MAPPED && it.missingOperations.isNotEmpty() })
    }

    @Test fun oneAndroidOperationHasAtMostOnePythonModuleOwner() {
        assertTrue(UnifiedBrainCapabilityCoverage.validateNoDuplicateOperationOwnership())
    }

    @Test fun gapsRemainExplicitRatherThanBeingReportedAsFullParity() {
        assertTrue(UnifiedBrainCapabilityCoverage.contracts.any { it.pythonModule == "dw_engine.media" && it.state == PythonParityState.PARTIAL })
        assertTrue(UnifiedBrainCapabilityCoverage.contracts.any { it.pythonModule == "dw_engine.learning" && it.gap.isNotBlank() })
    }
}
