package id.dw.terminal

import id.dw.terminal.core.CoreReply

/**
 * Projects encrypted local Core history into the existing Terminal transcript.
 * Negative IDs are reserved for local Core rows; gateway message IDs stay positive.
 */
internal fun CoreReply.toTerminalMessages(): List<TerminalMessage> {
    val seed = taskId.hashCode().toLong() and 0x7fffffffL
    val userId = -(seed * 2L + 1L)
    val assistantId = -(seed * 2L + 2L)
    return listOf(
        TerminalMessage(userId, "owner_to_dw", userText, "Core lokal"),
        TerminalMessage(assistantId, "dw_to_owner", assistantText, "Core · $state")
    )
}
