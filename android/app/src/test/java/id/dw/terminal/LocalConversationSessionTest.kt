package id.dw.terminal

import java.io.File
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.assertThrows
import org.junit.Test

class LocalConversationSessionTest {
    private class FakeEngine : LocalInferenceEngine {
        override suspend fun loadModel(modelFile: File) = Unit
        override suspend fun generate(prompt: String, maxTokens: Int): String = "Jawaban pertama"
        override suspend fun generateStructured(prompt: String, maxTokens: Int): String = "{}"
        override fun cancel() = Unit
        override fun close() = Unit
    }

    @Test
    fun includesRecentTurnsAndCurrentMessageWithinBound() {
        val session = LocalConversationSession(maxPromptBytes = 700)
        val prompt = session.buildPrompt("Apa kabar?")
        assertTrue(prompt.contains("Pemilik: Apa kabar?"))
        assertTrue(prompt.toByteArray(Charsets.UTF_8).size <= 700)
    }

    @Test
    fun carriesPriorTurnIntoNextPrompt() = runBlocking {
        val session = LocalConversationSession()
        session.reply(FakeEngine(), "Pertanyaan pertama")
        val nextPrompt = session.buildPrompt("Pertanyaan kedua")
        assertTrue(nextPrompt.contains("Pemilik: Pertanyaan pertama"))
        assertTrue(nextPrompt.contains("DW: Jawaban pertama"))
        assertTrue(nextPrompt.contains("Pemilik: Pertanyaan kedua"))
    }

    @Test
    fun structuredReplyUsesJsonInferenceAndJoinsConversationHistory() = runBlocking {
        val session = LocalConversationSession()
        val result = session.replyStructured(FakeEngine(), "Buat objek ringkas")
        assertEquals("{}", result)
        val nextPrompt = session.buildPrompt("Lanjutkan")
        assertTrue(nextPrompt.contains("DW: {}"))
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
    fun clearRemovesPreviousConversationContext() = runBlocking {
        val session = LocalConversationSession()
        session.reply(FakeEngine(), "Rahasia konteks lama")
        session.clear()
        val prompt = session.buildPrompt("Mulai lagi")
        assertFalse(prompt.contains("Rahasia konteks lama"))
        assertFalse(prompt.contains("Jawaban pertama"))
    }
}
