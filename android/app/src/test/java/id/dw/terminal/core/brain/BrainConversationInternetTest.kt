package id.dw.terminal.core.brain

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class BrainConversationInternetTest {
    private val brain = BrainConversationEngine()

    @Test
    fun explicitWebAndCurrentInformationRequestsEnableResearch() {
        assertTrue(brain.requiresInternet("Tolong cari di internet tentang Android 15"))
        assertTrue(brain.requiresInternet("Apa informasi terbaru tentang Kotlin?"))
        assertTrue(brain.requiresInternet("Berita terbaru hari ini"))
    }

    @Test
    fun ordinaryQuestionsRemainOfflineByDefault() {
        assertFalse(brain.requiresInternet("Apa itu struktur data?"))
        assertFalse(brain.requiresInternet("Jelaskan cara kerja SQLite"))
        assertFalse(brain.requiresInternet("Halo DW"))
    }

    @Test
    fun naturalLanguageQuestionsDoNotBecomeNeedsInputOnlyBecauseKnowledgeIsMissing() {
        val understanding = brain.understand("Mengapa proses sinkronisasi bisa tertunda?")
        assertTrue(understanding.intent == BrainConversationEngine.Intent.GENERAL_QUESTION)
        assertFalse(understanding.needsClarification)
    }

    @Test
    fun ownerKnowledgeAndConversationContextParticipateInUnderstanding() {
        val grounded = brain.understand(
            "Apa yang berlaku pada catatan ini?",
            savedKnowledge = listOf("Catatan owner tentang retensi knowledge")
        )
        assertTrue(grounded.matchedDomains.contains("owner_knowledge"))
        assertFalse(grounded.needsClarification)

        val contextual = brain.understand(
            "Lanjutkan bagian itu",
            recentTurns = listOf(BrainConversationEngine.Turn("Bahas sinkronisasi D1", "D1 memakai event versioned"))
        )
        assertTrue(contextual.intent == BrainConversationEngine.Intent.CONTEXT_REFERENCE)
        assertFalse(contextual.needsClarification)
    }

    @Test
    fun explicitResearchDoesNotRequireLocalDomainMatch() {
        val understanding = brain.understand("Cari di internet tentang topik astronomi")
        assertFalse(understanding.needsClarification)
    }
}
