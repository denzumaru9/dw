package id.dw.terminal.core.planning

import org.junit.Assert.*
import org.junit.Test

class TaskPlannerDynamicTest {
    private val planner = TaskPlanner()

    @Test fun selfModelCommandRoutesToRuntimeIntrospection() {
        val plan = planner.plan("/self-model")
        assertEquals(PlannedIntent.SELF_MODEL, plan.intent)
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("self_model_report", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test fun explicitCodeEngineRequestUsesRegisteredEngineeringWorkflow() {
        val plan = planner.plan("/code-engine improve the supplied module")
        assertEquals(PlannedIntent.CODING_WORKFLOW, plan.intent)
        assertEquals("brain.engineering", plan.capability)
        assertEquals("coding_workflow", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test fun knowledgeJournalVerificationRoutesThroughEncryptedLocalMemory() {
        val plan = planner.plan("/knowledge-journal")
        assertEquals(PlannedIntent.KNOWLEDGE_JOURNAL, plan.intent)
        assertEquals("memory.local", plan.capability)
        assertEquals("verify_journal", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test fun publicGitHubCommandsUseExplicitOnlineReadOnlyCapability() {
        val repository = planner.plan("/github-repo denzumaru9/dw")
        assertEquals(PlannedIntent.GITHUB_REPO_INSPECTION, repository.intent)
        assertEquals("github.readonly", repository.capability)
        assertEquals("inspect_public_repo", repository.operation)
        assertFalse(repository.requiresInference)
        val file = planner.plan("/github-file denzumaru9/dw README.md")
        assertEquals(PlannedIntent.GITHUB_FILE_READ, file.intent)
        assertEquals("read_public_file", file.operation)
        assertFalse(file.requiresInference)
    }

    @Test fun deterministicPlanIsBoundedAndDoesNotRequireModelInference() {
        val plan = planner.buildDeterministicPlan("Bandingkan dua pendekatan dan jelaskan trade-off.")
        assertTrue(plan.length <= 2000)
        assertTrue(plan.contains("DW BRAIN — DETERMINISTIC PLAN"))
        assertTrue(plan.contains("Mode: Core/Brain lokal; Qwen dan model generatif nonaktif."))
        assertTrue(plan.contains("Verifikasi hasil menggunakan evidence"))
    }

    @Test fun codeAndReviewRequestsBecomeDeterministicEngineeringPlans() {
        val code = planner.plan("Buatkan implementasi parser Kotlin")
        val review = planner.plan("Review source file Main.kt ini dan temukan bug")
        for (plan in listOf(code, review)) {
            assertEquals(PlannedIntent.BRAIN_PLAN, plan.intent)
            assertFalse(plan.requiresInference)
            assertEquals("brain.coordinator", plan.capability)
            assertEquals("deterministic_plan", plan.operation)
        }
        val content = planner.buildDeterministicPlan("Buatkan implementasi parser Kotlin")
        assertTrue(content.contains("rekomendasi perubahan"))
        assertTrue(content.contains("jangan menulis atau menjalankan patch otomatis"))
    }

    @Test fun plannerUsesTheSharedBrainUnderstandingInsteadOfReclassifyingTheRequest() {
        val sharedBrain = id.dw.terminal.core.brain.BrainConversationEngine()
        val understanding = sharedBrain.understand("Buatkan kode parser Kotlin")
        val plannerWithDifferentFallback = TaskPlanner { "conversation" to "fallback_only" }
        val plan = plannerWithDifferentFallback.plan("Buatkan kode parser Kotlin", understanding)
        assertEquals(PlannedIntent.BRAIN_PLAN, plan.intent)
        assertEquals("code", understanding.requestIntent)
    }

    @Test fun askLocalIsOnlyACompatibilityAliasForBrainConversation() {
        val plan = planner.plan("/ask-local Jelaskan tujuan")
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.conversation", plan.capability)
        assertEquals("reply", plan.operation)
    }

    @Test fun ordinaryConversationDoesNotRequireInference() {
        val plan = planner.plan("Apa perbedaan queue dan stack?")
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.conversation", plan.capability)
    }

    @Test fun learningLifecycleCommandsUseOneDedicatedCapability() {
        val status = planner.plan("/learning-status")
        assertEquals("brain.learning", status.capability)
        assertEquals("list_candidates", status.operation)
        val approve = planner.plan("/learning-approve candidate-123")
        assertEquals("brain.learning", approve.capability)
        assertEquals("approve_candidate", approve.operation)
        val rollback = planner.plan("/learning-rollback candidate-123")
        assertEquals("brain.learning", rollback.capability)
        assertEquals("rollback_candidate", rollback.operation)
        assertFalse(status.requiresInference || approve.requiresInference || rollback.requiresInference)
    }

    @Test fun resourceStatusUsesTheLocalCoreCoordinatorWithoutInference() {
        val plan = planner.plan("/resource-status")
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("resource_report", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test fun capabilityHealthUsesTheCoreCoordinatorWithoutInference() {
        val plan = planner.plan("/capability-health")
        assertEquals(PlannedIntent.CAPABILITY_HEALTH, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("health_report", plan.operation)
    }

    @Test fun globalBrainCycleUsesCoreCoordinatorWithoutLaunchingExecution() {
        val plan = planner.plan("/brain-cycle")
        assertEquals(PlannedIntent.BRAIN_CONTROL_CYCLE, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("run_control_cycle", plan.operation)
    }

    @Test fun structuredProblemAnalysisUsesCoreCoordinatorWithoutInference() {
        val plan = planner.plan("/brain-analyze")
        assertEquals(PlannedIntent.BRAIN_PROBLEM_ANALYSIS, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("analyze_problem", plan.operation)
    }

    @Test fun patchProposalValidationUsesReadOnlyEngineeringCapability() {
        val plan = planner.plan("/validate-patch-proposal")
        assertEquals(PlannedIntent.PATCH_PROPOSAL_VALIDATION, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.engineering", plan.capability)
        assertEquals("validate_patch_proposal", plan.operation)
    }

    @Test fun algorithmVerificationUsesBoundedIsolatedSandboxCapability() {
        val plan = planner.plan("/algorithm-verify")
        assertEquals(PlannedIntent.ALGORITHM_VERIFICATION, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.engineering", plan.capability)
        assertEquals("verify_algorithm_sandbox", plan.operation)
    }

    @Test
    fun memoryEnrollmentUsesExplicitOnlineCapabilityWithoutInference() {
        val plan = TaskPlanner().plan("/memory-enroll")
        assertEquals(PlannedIntent.MEMORY_ENROLLMENT, plan.intent)
        assertEquals("memory.sync", plan.goalGraph.steps.single().capability)
        assertEquals("enroll_installation", plan.goalGraph.steps.single().operation)
        assertFalse(plan.goalGraph.steps.single().requiresInference)
    }

    @Test
    fun memoryRevocationUsesOwnerScopedOnlineCapabilityWithoutInference() {
        val plan = planner.plan("/memory-revoke dw-android-00000000-0000-4000-8000-000000000001")
        assertEquals(PlannedIntent.MEMORY_REVOCATION, plan.intent)
        assertEquals("memory.sync", plan.capability)
        assertEquals("revoke_installation", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test
    fun memoryDeviceInventoryUsesOwnerScopedOnlineCapabilityWithoutInference() {
        val plan = planner.plan("/memory-devices")
        assertEquals("memory.sync", plan.capability)
        assertEquals("list_installations", plan.operation)
        assertFalse(plan.requiresInference)
    }

    @Test
    fun memorySyncRoutesToMetadataOnlyOnlineWorkflowWithoutInference() {
        val plan = planner.plan("/memory-sync")
        assertEquals(PlannedIntent.MEMORY_SYNC, plan.intent)
        assertEquals("memory.sync", plan.capability)
        assertEquals("sync_events", plan.operation)
        assertFalse(plan.requiresInference)
    }
}
