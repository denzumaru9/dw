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
        return TaskEvidence(taskId, capability, operation, output, digest(taskId, capability, operation, output))
    }

    fun verify(evidence: TaskEvidence, expectedTaskId: String): Boolean {
        if (evidence.taskId != expectedTaskId || evidence.output.length > MAX_EVIDENCE_CHARS) return false
        if (evidence.capability.isBlank() || evidence.operation.isBlank() || !SHA256.matches(evidence.sha256)) return false
        return MessageDigest.isEqual(
            evidence.sha256.toByteArray(Charsets.US_ASCII),
            digest(evidence.taskId, evidence.capability, evidence.operation, evidence.output)
                .toByteArray(Charsets.US_ASCII)
        )
    }

    private fun digest(taskId: String, capability: String, operation: String, output: String): String {
        // Length-prefix each UTF-8 field to avoid ambiguous concatenations.
        val canonical = listOf(taskId, capability, operation, output).joinToString("") { value ->
            val byteLength = value.toByteArray(Charsets.UTF_8).size
            "$byteLength:$value"
        }
        return MessageDigest.getInstance("SHA-256")
            .digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    companion object {
        private const val MAX_EVIDENCE_CHARS = 12000
        private val SHA256 = Regex("[0-9a-f]{64}")
    }
}
