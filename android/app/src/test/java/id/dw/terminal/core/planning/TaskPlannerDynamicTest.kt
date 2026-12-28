package id.dw.terminal.core.planning

import org.junit.Assert.*
import org.junit.Test

class TaskPlannerDynamicTest {
    private val planner = TaskPlanner()

    @Test fun modelPlanBecomesBoundedSequentialAllowlistedGraph() {
        val plan = planner.expandWithModel(
            "Bandingkan dua pendekatan dan jelaskan trade-off.",
            """
                1. Identifikasi kriteria dan informasi yang tersedia.
                2. Bandingkan kelebihan serta keterbatasan setiap pendekatan.
                3. Susun kesimpulan yang menjawab kebutuhan.
            """.trimIndent()
        )
        assertEquals(3, plan.goalGraph.steps.size)
        assertEquals("goal-1", plan.goalGraph.steps[0].stepId)
        assertEquals("goal-2", plan.goalGraph.steps[1].stepId)
        assertEquals("goal-1", plan.goalGraph.steps[1].dependsOnStepId)
        assertTrue(plan.goalGraph.steps.all {
            it.capability == "inference.local" && it.operation == "generate" && it.requiresInference
        })
    }

    @Test fun malformedOrExternalActionPlanFallsBackToSafeCognitiveSteps() {
        val malformed = planner.expandWithModel("Jelaskan topik.", "Ini rencana bebas tanpa nomor.")
        val external = planner.expandWithModel(
            "Jelaskan topik.",
            """
                1. Cari informasi di internet dan unduh dokumen.
                2. Susun jawaban dari hasilnya.
            """.trimIndent()
        )
        val indonesianAction = planner.expandWithModel(
            "Jelaskan topik.",
            """
                1. Hapus file yang tidak diperlukan.
                2. Mengirim hasilnya melalui email.
            """.trimIndent()
        )
        val oversized = planner.expandWithModel(
            "Jelaskan topik.",
            (1..6).joinToString("\n") { "$it. Susun dan periksa bagian hasil tahap $it." }
        )
        assertEquals(3, malformed.goalGraph.steps.size)
        assertEquals(3, external.goalGraph.steps.size)
        assertEquals(3, indonesianAction.goalGraph.steps.size)
        assertEquals(3, oversized.goalGraph.steps.size)
        assertTrue(external.goalGraph.steps.all { it.capability == "inference.local" })
        assertTrue(indonesianAction.goalGraph.steps.all { it.capability == "inference.local" })
    }

    @Test fun planningPromptIsBoundedAndDeclaresNoExternalAuthority() {
        val prompt = planner.buildPlanningPrompt("x".repeat(3400))
        assertTrue(prompt.length <= 3900)
        assertTrue(prompt.contains("jangan membuat capability"))
        assertTrue(prompt.contains("PERMINTAAN:"))
    }
}
