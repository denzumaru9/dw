package id.dw.terminal.core.memory

import java.security.MessageDigest

data class KnowledgeJournalRecord(
    val sequence: Long,
    val entryId: String,
    val eventType: String,
    val sourceId: String,
    val contentSha256: String,
    val previousHash: String,
    val eventHash: String,
    val createdAt: Long
)

/** Deterministic hash-chain verification for provenance events. */
object KnowledgeJournalIntegrity {
    const val GENESIS = "0000000000000000000000000000000000000000000000000000000000000000"

    fun digest(
        sequence: Long,
        entryId: String,
        eventType: String,
        sourceId: String,
        contentSha256: String,
        previousHash: String,
        createdAt: Long
    ): String {
        require(sequence > 0 && createdAt > 0)
        require(entryId.isNotBlank() && entryId.length <= 96)
        require(eventType in setOf("knowledge_added", "knowledge_expired", "learning_candidate"))
        require(sourceId.isNotBlank() && sourceId.length <= 200)
        require(contentSha256.matches(Regex("[0-9a-f]{64}")))
        require(previousHash.matches(Regex("[0-9a-f]{64}")))
        val fields = listOf(
            sequence.toString(), entryId, eventType, sourceId,
            contentSha256, previousHash, createdAt.toString()
        )
        val canonical = fields.joinToString("") { field ->
            val bytes = field.toByteArray(Charsets.UTF_8)
            "${bytes.size}:${field}"
        }
        return MessageDigest.getInstance("SHA-256")
            .digest(canonical.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    fun verify(records: List<KnowledgeJournalRecord>): Boolean {
        if (records.size > MAX_RECORDS) return false
        var previous = GENESIS
        var expectedSequence = 1L
        for (record in records) {
            if (record.sequence != expectedSequence || record.previousHash != previous) return false
            val expected = runCatching {
                digest(
                    record.sequence, record.entryId, record.eventType, record.sourceId,
                    record.contentSha256, record.previousHash, record.createdAt
                )
            }.getOrNull() ?: return false
            if (!MessageDigest.isEqual(
                    expected.toByteArray(Charsets.US_ASCII),
                    record.eventHash.toByteArray(Charsets.US_ASCII)
                )) return false
            previous = record.eventHash
            expectedSequence += 1
        }
        return true
    }

    const val MAX_RECORDS = 100_000
}
