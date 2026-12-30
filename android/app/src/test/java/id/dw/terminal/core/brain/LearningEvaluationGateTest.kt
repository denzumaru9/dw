package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class LearningEvaluationGateTest {
    private val manifest = "a".repeat(64)

    private fun observations(candidateWins: Boolean = true, regression: Boolean = false) =
        (0 until 30).map { index ->
            LearningBenchmarkObservation(
                taskId = "heldout-$index",
                baselinePassed = index < 15,
                candidatePassed = when {
                    regression && index == 0 -> false
                    candidateWins && index < 20 -> true
                    else -> index < 15
                }
            )
        }

    @Test fun evaluatorRequiresUniqueFrozenHeldOutTasksAndScoresPairedOutcomes() {
        val evidence = LearningBenchmarkEvaluator.evaluate(manifest, "run-001", observations())
        assertEquals(30, evidence.heldOutSamples)
        assertEquals(500, evidence.baselineScorePermille)
        assertEquals(666, evidence.candidateScorePermille)
        assertEquals(0, evidence.regressionCount)
        assertTrue(evidence.qualifiesForOwnerReview)
        assertEquals(64, evidence.evidenceSha256.length)
    }

    @Test fun evaluatorRejectsTooFewOrDuplicateSamples() {
        try {
            LearningBenchmarkEvaluator.evaluate(manifest, "run-001", observations().take(29))
            fail("Expected minimum held-out sample gate.")
        } catch (_: IllegalArgumentException) { }
        val duplicate = observations().toMutableList().also { it[1] = it[0] }
        try {
            LearningBenchmarkEvaluator.evaluate(manifest, "run-002", duplicate)
            fail("Expected duplicate task rejection.")
        } catch (_: IllegalArgumentException) { }
    }

    @Test fun regressionPreventsPromotionEvenWhenAggregateScoreImproves() {
        val evidence = LearningBenchmarkEvaluator.evaluate(manifest, "run-003", observations(regression = true))
        assertFalse(evidence.qualifiesForOwnerReview)
        assertEquals(
            LearningPromotionState.REJECTED,
            LearningPromotionGate.transition(LearningPromotionState.PENDING, evidence, false, false)
        )
        try {
            LearningPromotionGate.transition(LearningPromotionState.PENDING, evidence, true, false)
            fail("Owner approval must not bypass benchmark regressions.")
        } catch (_: IllegalArgumentException) { }
    }

    @Test fun passingEvaluationStillRequiresExplicitOwnerApprovalAndRollbackIsAppendOnly() {
        val evidence = LearningBenchmarkEvaluator.evaluate(manifest, "run-004", observations())
        assertEquals(
            LearningPromotionState.EVALUATED,
            LearningPromotionGate.transition(LearningPromotionState.PENDING, evidence, false, false)
        )
        assertEquals(
            LearningPromotionState.APPROVED,
            LearningPromotionGate.transition(LearningPromotionState.EVALUATED, evidence, true, false)
        )
        assertEquals(
            LearningPromotionState.ROLLED_BACK,
            LearningPromotionGate.transition(LearningPromotionState.APPROVED, evidence, false, true)
        )
    }
}
