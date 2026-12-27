package id.dw.terminal.core.validation

import java.security.MessageDigest

data class TaskEvidence(
    val taskId: String,
    val capability: String,
    val operation: String,
    val output: String,
    val sha256: String
)

class EvidenceVerifier {
    fun create(taskId: String, capability: String, operation: String, output: String): TaskEvidence {
        require(taskId.isNotBlank() && capability.isNotBlank() && operation.isNotBlank())
        require(output.length <= MAX_EVIDENCE_CHARS)
        return TaskEvidence(taskId, capability, operation, output, digest(output))
    }

    fun verify(evidence: TaskEvidence, expectedTaskId: String): Boolean {
        if (evidence.taskId != expectedTaskId || evidence.output.length > MAX_EVIDENCE_CHARS) return false
        if (!SHA256.matches(evidence.sha256)) return false
        return MessageDigest.isEqual(
            evidence.sha256.toByteArray(Charsets.US_ASCII),
            digest(evidence.output).toByteArray(Charsets.US_ASCII)
        )
    }

    private fun digest(value: String): String = MessageDigest.getInstance("SHA-256")
        .digest(value.toByteArray(Charsets.UTF_8))
        .joinToString("") { "%02x".format(it.toInt() and 0xff) }

    companion object {
        private const val MAX_EVIDENCE_CHARS = 12000
        private val SHA256 = Regex("[0-9a-f]{64}")
    }
}
