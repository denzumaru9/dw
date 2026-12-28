package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BrainControlCycleTest {
    @Test
    fun boundedControlTickObservesDecidesAndNeverStartsExecution() {
        val engine = BrainObjectiveEngine(
            listOf(BrainObjective("objective-a", "Do a bounded task", acceptance = listOf("verified"))),
            evidenceVerifier = { true }
        )
        val journal = mutableListOf<String>()
        val cycle = BrainControlCycle(engine, authorizeObjective = { it.risk == "low" || it.risk == "normal" }) { kind, _ ->
            journal += kind
        }
        val state = ReconciledBrainState(3, "task_started", listOf("task-a"), emptyList(), emptyList(), emptyList(), false)

        val result = cycle.runCycle(1, state, listOf("core.status/read healthy=true"))

        assertEquals(DecisionAction.CONTINUE, result.decision.action)
        assertEquals("objective-a", result.decision.objectiveId)
        assertEquals(BrainStatus.READY, result.observation.status)
        assertFalse(result.executionStarted)
        assertEquals(listOf("unified_brain_observation", "unified_brain_decision", "unified_brain_control_cycle"), journal)
    }

    @Test
    fun noEligibleObjectivesRequiresOwnerAndAcceptedObjectivesComplete() {
        val empty = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
        val state = ReconciledBrainState(0, null, emptyList(), emptyList(), emptyList(), emptyList(), false)
        assertEquals(DecisionAction.NEEDS_OWNER, empty.runCycle(0, state, emptyList()).decision.action)

        val engine = BrainObjectiveEngine(listOf(BrainObjective("a", "A", acceptance = listOf("ok"))), { true })
        engine.activate("a")
        engine.accept("a", listOf(BrainEvidence("ok", "test", "a".repeat(64), "test")))
        val complete = BrainControlCycle(engine, { true }) { _, _ -> }
        assertEquals(DecisionAction.COMPLETE, complete.runCycle(0, state, emptyList()).decision.action)
    }

    @Test
    fun problemAnalyzerOrdersDependenciesAndReportsMissingConflictAndCycle() {
        val valid = listOf(
            BrainRequirement("first", "First"),
            BrainRequirement("second", "Second", dependsOn = setOf("first")),
            BrainRequirement("third", "Third", dependsOn = setOf("second"))
        )
        val analysis = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
            .analyzeRequirements(valid)
        assertTrue(analysis.ready)
        assertEquals(listOf("first", "second", "third"), analysis.orderedIds)

        val invalid = listOf(
            BrainRequirement("a", "A", dependsOn = setOf("missing", "b"), conflictsWith = setOf("b")),
            BrainRequirement("b", "B", dependsOn = setOf("a"))
        )
        val blocked = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
            .analyzeRequirements(invalid)
        assertFalse(blocked.ready)
        assertEquals(listOf("missing"), blocked.missingDependencies.getValue("a"))
        assertEquals(listOf("a" to "b"), blocked.conflicts)
        assertEquals(listOf("a", "b"), blocked.blockedByDependencies)
        assertEquals(listOf(listOf("a", "b")), blocked.dependencyCycles)
        val asymmetricConflict = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
            .analyzeRequirements(listOf(
                BrainRequirement("alpha", "Alpha"),
                BrainRequirement("beta", "Beta", conflictsWith = setOf("alpha"))
            ))
        assertEquals(listOf("alpha" to "beta"), asymmetricConflict.conflicts)
    }

    @Test
    fun problemAnalyzerHonorsCompletedPrerequisiteAndRejectsUnknownCompletedId() {
        val requirements = listOf(
            BrainRequirement("a", "A"),
            BrainRequirement("b", "B", dependsOn = setOf("a"))
        )
        val result = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
            .analyzeRequirements(requirements, completedIds = setOf("a"))
        assertTrue(result.ready)
        assertEquals(listOf("b"), result.orderedIds)
        assertTrue(runCatching {
            BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
                .analyzeRequirements(requirements, completedIds = setOf("unknown"))
        }.isFailure)
    }
}
