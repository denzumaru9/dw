package id.dw.terminal.core.memory

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class KnowledgeJournalIntegrityTest {
    private fun record(
        sequence: Long,
        previous: String,
        entry: String = "entry-$sequence",
        digest: String = "a".repeat(64),
        timestamp: Long = sequence * 1000
    ): KnowledgeJournalRecord {
        val eventHash = KnowledgeJournalIntegrity.digest(
            sequence, entry, "knowledge_added", "owner-source", digest, previous, timestamp
        )
        return KnowledgeJournalRecord(
            sequence, entry, "knowledge_added", "owner-source", digest,
            previous, eventHash, timestamp
        )
    }

    @Test
    fun verifiesAnOrderedAppendOnlyChain() {
        val first = record(1, KnowledgeJournalIntegrity.GENESIS)
        val second = record(2, first.eventHash)
        assertTrue(KnowledgeJournalIntegrity.verify(listOf(first, second)))
    }

    @Test
    fun rejectsTamperedPayloadAndBrokenLinks() {
        val first = record(1, KnowledgeJournalIntegrity.GENESIS)
        val second = record(2, first.eventHash)
        assertFalse(KnowledgeJournalIntegrity.verify(listOf(first, second.copy(sourceId = "forged"))))
        assertFalse(KnowledgeJournalIntegrity.verify(listOf(first, second.copy(previousHash = "b".repeat(64)))))
    }

    @Test
    fun rejectsMissingReorderedAndOversizedHistory() {
        val first = record(1, KnowledgeJournalIntegrity.GENESIS)
        val second = record(2, first.eventHash)
        assertFalse(KnowledgeJournalIntegrity.verify(listOf(second)))
        assertFalse(KnowledgeJournalIntegrity.verify(listOf(second, first)))
        assertFalse(KnowledgeJournalIntegrity.verify(List(KnowledgeJournalIntegrity.MAX_RECORDS + 1) { first }))
    }
}
