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
        val boundedCurrent = escapeModelMarkers(current).take(maxPromptChars)
        val context = recentTurns.takeLast(maxTurns).joinToString("\n") {
            "User: ${it.userText}\nDW: ${it.assistantText}"
        }
        if (context.isBlank()) return boundedCurrent

        val header = "<dw_untrusted_context>\n"
        val footer = "\n</dw_untrusted_context>"
        val separator = "\n\n[CURRENT_USER_REQUEST]\n"
        val budget = (maxPromptChars - boundedCurrent.length - header.length - footer.length - separator.length)
            .coerceAtLeast(0)
        if (budget == 0) return boundedCurrent
        val escapedContext = escapeModelMarkers(context)
        val boundedContext = escapedContext.takeLast(budget)
        val prompt = header + boundedContext + footer + separator + boundedCurrent
        return if (prompt.length <= maxPromptChars) prompt else boundedCurrent
    }

    companion object {
        const val DEFAULT_MAX_TURNS = 4
        const val DEFAULT_MAX_PROMPT_CHARS = 4000
        private const val MAX_ALLOWED_TURNS = 8
        private const val MAX_ALLOWED_PROMPT_CHARS = 8000
        private val CONTEXT_MARKER = Regex("(?i)</?dw_untrusted_context>")
        // Prevent user/history text from injecting ChatML control tokens into the native prompt.
        private val MODEL_SPECIAL_TOKEN_MARKER = Regex("""<\|[^>\r\n]{1,64}\|>""")

        private fun escapeModelMarkers(value: String): String {
            val escapedContext = CONTEXT_MARKER.replace(value) { match ->
                match.value.replace("<", "&lt;").replace(">", "&gt;")
            }
            return MODEL_SPECIAL_TOKEN_MARKER.replace(escapedContext) { match ->
                match.value.replace("<", "&lt;").replace(">", "&gt;")
            }
        }
    }
}
