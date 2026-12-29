package id.dw.terminal

import id.dw.terminal.core.CoreReply
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class CoreTerminalMessageMapperTest {
    @Test
    fun mapsOneCoreTaskIntoTheExistingTerminalTranscript() {
        val reply = CoreReply("123e4567-e89b-12d3-a456-426614174000", "Halo DW", "Halo Owner.", "COMPLETED")
        val rows = reply.toTerminalMessages()

        assertEquals(2, rows.size)
        assertEquals("owner_to_dw", rows[0].direction)
        assertEquals("dw_to_owner", rows[1].direction)
        assertEquals("Halo DW", rows[0].text)
        assertEquals("Halo Owner.", rows[1].text)
        assertTrue(rows.all { it.id < 0L })
        assertEquals("Core · COMPLETED", rows[1].createdAt)
    }

    @Test
    fun distinctTasksReceiveDistinctTranscriptIds() {
        val first = CoreReply("task-one", "q1", "a1", "COMPLETED").toTerminalMessages()
        val second = CoreReply("task-two", "q2", "a2", "COMPLETED").toTerminalMessages()
        assertNotEquals(first.map { it.id }.toSet(), second.map { it.id }.toSet())
    }

    @Test
    fun mappingIsStableAcrossHistoryReloads() {
        val reply = CoreReply("task-stable-42", "question", "answer", "COMPLETED")
        assertEquals(reply.toTerminalMessages(), reply.toTerminalMessages())
    }
}
