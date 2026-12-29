package id.dw.terminal.core.brain

import org.junit.Assert.*
import org.junit.Test

class NativeCognitiveEngineTest {
    private val engine = NativeCognitiveEngine()

    @Test fun explicitCausalRelationIsQualified() {
        val result = engine.think("Aplikasi berhenti karena service dihentikan sistem", emptyList(), emptyList(), listOf("core.status"))
        assertNotNull(result.response)
        assertEquals(1, result.causalRelations.size)
        assertTrue(result.response!!.contains("belum"))
        assertEquals("heuristic_not_empirically_calibrated", result.evaluation.calibration)
    }

    @Test fun diagnosticSignalsProduceHypothesesNotFacts() {
        val result = engine.think("Aplikasi crash setelah onStop dan muncul error lifecycle", emptyList(), emptyList(), emptyList())
        assertTrue(result.hypotheses.isNotEmpty())
        assertTrue(result.response!!.contains("hipotesis"))
        assertTrue(result.evaluation.confidencePermille <= 450)
    }

    @Test fun existingSymbolicReasonerIsIntegrated() {
        val result = engine.think("andi lebih tinggi dari budi, budi lebih tinggi dari cici, siapa paling tinggi?", emptyList(), emptyList(), emptyList())
        assertNotNull(result.response)
        assertTrue(result.response!!.contains("andi", true))
        assertTrue(result.response!!.contains("premis"))
    }

    @Test fun selfModelAndThreeMemoryChannelsAreExposed() {
        val result = engine.think(
            "apa kemampuan dw?",
            listOf(BrainConversationEngine.Turn("halo", "hai")),
            listOf("Fakta lokal"),
            listOf("core.status", "memory.local")
        )
        assertEquals(1, result.memory.episodicCount)
        assertEquals(1, result.memory.semanticCount)
        assertEquals(2, result.memory.proceduralCapabilityCount)
        assertEquals(0, result.memory.proceduralCount)
        assertFalse(result.selfModel.externalModelRequired)
        assertTrue(result.selfModel.executionAuthority.contains("Owner"))
        assertTrue(result.cognitiveTrace.containsAll(listOf("observe", "understand", "reason", "learn_and_adapt", "metacognition", "language_generation", "evaluate_and_calibrate", "cycle_complete")))
    }

    @Test fun correctionSignalCanBypassGenericUnknownClarification() {
        assertTrue(engine.isOwnerCorrection("Jawaban salah, koreksi: konteks baru"))
        assertFalse(engine.isOwnerCorrection("Saya ingin membahas topik baru"))
    }

    @Test fun correctionIsNotPromotedToTrustedKnowledge() {
        val result = engine.think("Jawaban salah, koreksi: service masih hidup saat Activity berhenti", emptyList(), emptyList(), emptyList())
        assertNotNull(result.learningSignal)
        assertTrue(result.response!!.contains("belum diverifikasi"))
        assertFalse(result.evaluation.evidenceGrounded)
    }

    @Test fun unsupportedQuestionDoesNotReceiveInventedNativeAnswer() {
        val result = engine.think("Jelaskan fenomena yang belum pernah tercatat ini", emptyList(), emptyList(), emptyList())
        assertNull(result.response)
        assertTrue(result.evaluation.confidencePermille <= 300)
        assertFalse(result.evaluation.evidenceGrounded)
    }

    @Test fun actionGoalRemainsOwnerBounded() {
        val result = engine.think("tolong lakukan tindakan baru", emptyList(), emptyList(), emptyList())
        assertEquals("plan_authorized_action", result.goal.kind)
        assertTrue(result.goal.requiresOwnerInput)
    }
}
