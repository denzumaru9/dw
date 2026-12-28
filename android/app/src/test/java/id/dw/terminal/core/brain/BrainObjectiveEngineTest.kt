package id.dw.terminal.core.brain

import org.junit.Assert.*
import org.junit.Test

class BrainObjectiveEngineTest {
    private val digest = "a".repeat(64)
    private fun evidence(criterion: String) =
        BrainEvidence(criterion, "test://fixture", digest, "test-verifier")

    @Test fun dependencyGraphControlsReadinessAndAcceptance() {
        val engine = BrainObjectiveEngine(
            listOf(
                BrainObjective("first", "First", acceptance = listOf("unit")),
                BrainObjective("second", "Second", dependsOn = listOf("first"), acceptance = listOf("device"))
            ),
            evidenceVerifier = { it.verifier == "test-verifier" }
        )
        assertEquals(listOf("first"), engine.ready().map { it.objective.id })
        engine.activate("first")
        engine.accept("first", listOf(evidence("unit")))
        assertEquals(listOf("second"), engine.ready().map { it.objective.id })
        engine.activate("second")
        engine.accept("second", listOf(evidence("device")))
        assertEquals(ObjectiveState.ACCEPTED, engine.get("second").state)
    }

    @Test fun missingVerifierAndMissingCriteriaCannotAccept() {
        val noVerifier = BrainObjectiveEngine(listOf(BrainObjective("a", "A")))
        noVerifier.activate("a")
        assertThrows(IllegalStateException::class.java) { noVerifier.accept("a", listOf(evidence("ok"))) }

        val engine = BrainObjectiveEngine(listOf(BrainObjective("b", "B", acceptance = listOf("required"))),
            evidenceVerifier = { true })
        engine.activate("b")
        assertThrows(IllegalArgumentException::class.java) { engine.accept("b", listOf(evidence("other"))) }
    }

    @Test fun rejectsMissingDependenciesAndCycles() {
        assertThrows(IllegalArgumentException::class.java) {
            BrainObjectiveEngine(listOf(BrainObjective("a", "A", dependsOn = listOf("missing"))))
        }
        assertThrows(IllegalArgumentException::class.java) {
            BrainObjectiveEngine(listOf(
                BrainObjective("a", "A", dependsOn = listOf("b")),
                BrainObjective("b", "B", dependsOn = listOf("a"))
            ))
        }
    }

    @Test fun restoreIsAtomicAndReverifiesAcceptedEvidence() {
        var trusted = true
        val engine = BrainObjectiveEngine(
            listOf(BrainObjective("a", "A", acceptance = listOf("done"))),
            evidenceVerifier = { trusted && it.sha256 == digest }
        )
        engine.activate("a")
        engine.accept("a", listOf(evidence("done")))
        val snapshot = engine.snapshot()
        trusted = false
        assertThrows(IllegalArgumentException::class.java) { engine.restore(snapshot) }
        assertEquals(ObjectiveState.ACCEPTED, engine.get("a").state)
    }

    @Test fun failedEvidenceCanBeStoredButCannotAcceptAnObjective() {
        val engine = BrainObjectiveEngine(
            listOf(BrainObjective("failed", "Failed evidence", acceptance = listOf("done"))),
            evidenceVerifier = { true }
        )
        engine.activate("failed")
        val failed = evidence("done").copy(passed = false)
        assertThrows(IllegalArgumentException::class.java) {
            engine.accept("failed", listOf(failed))
        }
        assertEquals(ObjectiveState.ACTIVE, engine.get("failed").state)
    }

    @Test fun decisionAndEvidenceContractsAreBounded() {
        assertThrows(IllegalArgumentException::class.java) {
            BrainDecision(DecisionAction.BLOCK, " ")
        }
        assertThrows(IllegalArgumentException::class.java) {
            BrainEvidence("criterion", "source", "BAD", "verifier")
        }
        assertEquals("needs_owner", BrainDecision(DecisionAction.NEEDS_OWNER, "approval").action.wireValue)
    }
}
