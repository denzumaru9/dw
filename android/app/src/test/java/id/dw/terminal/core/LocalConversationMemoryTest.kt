package id.dw.terminal.core

import id.dw.terminal.core.memory.ConversationTurn
import id.dw.terminal.core.memory.LocalConversationMemory
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LocalConversationMemoryTest {
    @Test
    fun currentRequestIsPreservedWhenHistoryExceedsBudget() {
        val memory = LocalConversationMemory(maxTurns = 8, maxPromptChars = 256)
        val current = "Permintaan terbaru yang harus tetap utuh."
        val turns = (0..7).map { ConversationTurn("old-user-$it", "old-answer-$it ".repeat(20)) }

        val prompt = memory.buildPrompt(current, turns)

        assertTrue(prompt.contains(current))
        assertTrue(prompt.length <= 256)
    }

    @Test
    fun onlyMostRecentTurnsAreIncluded() {
        val memory = LocalConversationMemory(maxTurns = 4, maxPromptChars = 1200)
        val turns = (0..5).map { ConversationTurn("turn-$it", "answer-$it") }

        val prompt = memory.buildPrompt("current request", turns)

        assertFalse(prompt.contains("turn-0"))
        assertFalse(prompt.contains("turn-1"))
        assertTrue(prompt.contains("turn-2"))
        assertTrue(prompt.contains("turn-5"))
        assertTrue(prompt.contains("current request"))
    }
    @Test
    fun longCurrentRequestKeepsInstructionPrefixWithinBudget() {
        val memory = LocalConversationMemory(maxTurns = 4, maxPromptChars = 256)
        val current = "INSTRUCTION: " + "content ".repeat(80)
        val prompt = memory.buildPrompt(current, emptyList())

        assertTrue(prompt.startsWith("INSTRUCTION:"))
        assertTrue(prompt.length <= 256)
    }
}
