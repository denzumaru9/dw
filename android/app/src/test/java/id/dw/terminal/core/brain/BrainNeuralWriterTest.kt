package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrainNeuralWriterTest {
    private val brain = BrainConversationEngine()

    @Test fun onlyExplicitWritingRequestsUseTheNetwork() {
        assertEquals("sqlite", BrainNeuralWriter.topic("/karang sqlite"))
        assertEquals("database", BrainNeuralWriter.topic("Buatkan karangan tentang database."))
        assertNull(BrainNeuralWriter.topic("Apa itu SQLite?"))
        assertFalse(brain.understand("/karang sqlite").needsClarification)
    }

    @Test fun writesLabelledTextAboutAKnownTopicDeterministically() {
        val first = brain.reply("/karang sqlite")
        assertTrue(first, first.lowercase().contains("sqlite"))
        assertTrue(first.contains("Karangan eksperimen"))
        assertEquals(first, brain.reply("/karang sqlite"))
    }

    @Test fun learnsFromOwnerNotes() {
        val reply = brain.reply("/karang kucing", savedKnowledge = listOf("[OWNER KNOWLEDGE]\nKucing saya bernama Miko dan suka tidur di kursi."))
        assertTrue(reply, reply.lowercase().contains("kucing"))
    }

    @Test fun unknownTopicsAreNotInvented() {
        assertTrue(brain.reply("/karang astronomi").startsWith("Saya belum punya bahan"))
    }
}
