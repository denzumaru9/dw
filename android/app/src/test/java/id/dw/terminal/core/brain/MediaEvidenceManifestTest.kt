package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MediaEvidenceManifestTest {
    private val digest = "a".repeat(64)

    @Test
    fun mediaManifestBindsInputAndExtractedTextWithoutStoringLocation() {
        val manifest = MediaEvidenceManifest.create(
            "lesson.pdf", "application/pdf", "EXTRACTED_TEXT", digest, "verified lesson text", 1234
        )
        assertTrue(manifest.auditLine().contains("input_sha256=$digest"))
        assertTrue(manifest.auditLine().contains("provenance=explicit_document_picker"))
        assertFalse(manifest.auditLine().contains("content://"))
        assertFalse(manifest.auditLine().contains("/storage/"))
    }

    @Test
    fun learningRequiresHeldOutImprovementNoRegressionAndOwnerApproval() {
        val evidence = LearningEvaluationEvidence(digest, 700, 760, 30, 0, "b".repeat(64), "eval-v1")
        assertTrue(evidence.qualifies())
        assertEquals(LearningPromotionState.EVALUATED,
            LearningPromotionGate.transition(LearningPromotionState.PENDING, evidence, ownerApproved = false, rollbackRequested = false))
        assertEquals(LearningPromotionState.APPROVED,
            LearningPromotionGate.transition(LearningPromotionState.EVALUATED, evidence, ownerApproved = true, rollbackRequested = false))
        assertEquals(LearningPromotionState.ROLLED_BACK,
            LearningPromotionGate.transition(LearningPromotionState.APPROVED, evidence, ownerApproved = true, rollbackRequested = true))
    }

    @Test
    fun learningRejectsSmallHeldOutSetRegressionsAndAutomaticPromotion() {
        val small = LearningEvaluationEvidence(digest, 700, 900, 5, 0, "b".repeat(64), "eval-v1")
        assertFalse(small.qualifies())
        val regressed = LearningEvaluationEvidence(digest, 700, 760, 30, 1, "b".repeat(64), "eval-v1")
        assertFalse(regressed.qualifies())
        assertEquals(LearningPromotionState.REJECTED,
            LearningPromotionGate.transition(LearningPromotionState.PENDING, regressed, ownerApproved = false, rollbackRequested = false))
    }
}
