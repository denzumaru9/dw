package id.dw.terminal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assert.assertThrows
import org.junit.Test

class LocalConversationSessionTest {
    @Test
    fun includesRecentTurnsAndCurrentMessageWithinBound() {
        val session = LocalConversationSession(maxPromptBytes = 700)
        val prompt = session.buildPrompt("Apa kabar?")
        assertTrue(prompt.contains("Pemilik: Apa kabar?"))
        assertTrue(prompt.toByteArray(Charsets.UTF_8).size <= 700)
    }

    @Test
    fun rejectsOversizedCurrentMessageBeforeInference() {
        val session = LocalConversationSession(maxCurrentMessageBytes = 8)
        assertThrows(IllegalArgumentException::class.java) {
            session.buildPrompt("Pesan ini terlalu panjang")
        }
    }

    @Test
    fun rejectsEmptyMessages() {
        assertThrows(IllegalArgumentException::class.java) {
            LocalConversationSession().buildPrompt("  ")
        }
    }

    @Test
    fun clearRemovesPreviousConversationContext() {
        val session = LocalConversationSession()
        session.clear()
        val prompt = session.buildPrompt("Mulai lagi")
        assertEquals(false, prompt.contains("Riwayat sebelumnya"))
    }
}
