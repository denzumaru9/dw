package id.dw.terminal.core.memory

data class ConversationTurn(val userText: String, val assistantText: String)

class LocalConversationMemory(
    private val maxTurns: Int = DEFAULT_MAX_TURNS,
    private val maxPromptChars: Int = DEFAULT_MAX_PROMPT_CHARS
) {
    init {
        require(maxTurns in 0..MAX_ALLOWED_TURNS)
        require(maxPromptChars in 256..MAX_ALLOWED_PROMPT_CHARS)
    }

    fun buildPrompt(current: String, recentTurns: List<ConversationTurn>): String {
        require(current.isNotBlank())
        val boundedCurrent = current.takeLast(maxPromptChars)
        val context = recentTurns.takeLast(maxTurns).joinToString("\n") {
            "User: ${it.userText}\nDW: ${it.assistantText}"
        }
        if (context.isBlank()) return boundedCurrent

        val header = "Previous local conversation:\n"
        val separator = "\n\nCurrent user message:\n"
        val budget = (maxPromptChars - boundedCurrent.length - header.length - separator.length)
            .coerceAtLeast(0)
        if (budget == 0) return boundedCurrent
        val boundedContext = context.takeLast(budget)
        val prompt = header + boundedContext + separator + boundedCurrent
        return if (prompt.length <= maxPromptChars) prompt else boundedCurrent
    }

    companion object {
        const val DEFAULT_MAX_TURNS = 4
        const val DEFAULT_MAX_PROMPT_CHARS = 4000
        private const val MAX_ALLOWED_TURNS = 8
        private const val MAX_ALLOWED_PROMPT_CHARS = 8000
    }
}
