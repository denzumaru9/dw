package id.dw.terminal

import id.dw.terminal.core.CoreReply
import java.nio.ByteBuffer
import java.security.MessageDigest

/**
 * Projects encrypted local Core history into the existing Terminal transcript.
 * Negative IDs are reserved for local Core rows; gateway message IDs stay positive.
 */
internal fun CoreReply.toTerminalMessages(): List<TerminalMessage> {
    val digest = MessageDigest.getInstance("SHA-256").digest(taskId.toByteArray(Charsets.UTF_8))
    val seed = ByteBuffer.wrap(digest).getLong() and 0x3ffffffffffffffeL
    val userId = -(seed * 2L + 1L)
    val assistantId = -(seed * 2L + 2L)
    return listOf(
        TerminalMessage(userId, "owner_to_dw", userText, "Core lokal"),
        TerminalMessage(assistantId, "dw_to_owner", assistantText, "Core · $state")
    )
}
