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
    fun explicitResearchDoesNotRequireLocalDomainMatch() {
        val understanding = brain.understand("Cari di internet tentang topik astronomi")
        assertFalse(understanding.needsClarification)
    }
}
