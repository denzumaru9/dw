package id.dw.terminal.core.memory

import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import java.security.MessageDigest

class EncryptedKnowledgeBackupTest {
    private fun digest(value: String) = MessageDigest.getInstance("SHA-256")
        .digest(value.toByteArray()).joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private fun snapshot(): String {
        val content = "verified owner note"
        return JSONObject().put("schema_version", 1).put("owner_scope", "owner-local")
            .put("created_at", 1_800_000_000L)
            .put("knowledge", JSONArray().put(JSONObject().put("id", "note-1")
                .put("content", content).put("content_sha256", digest(content))))
            .put("journal", JSONArray().put(JSONObject()
                .put("sequence", 1)
                .put("entry_id", "note-1")
                .put("event_type", "knowledge_added")
                .put("source_id", "owner")
                .put("content_sha256", digest(content))
                .put("previous_hash", KnowledgeJournalIntegrity.GENESIS)
                .put("event_hash", KnowledgeJournalIntegrity.digest(
                    1, "note-1", "knowledge_added", "owner", digest(content),
                    KnowledgeJournalIntegrity.GENESIS, 1_800_000_000L
                ))
                .put("created_at", 1_800_000_000L))).toString()
    }

    @Test fun encryptsAndRestoresCanonicalSnapshotAndClearsPassphraseBuffer() {
        val secret = "a-long-test-passphrase".toCharArray()
        val encrypted = EncryptedKnowledgeBackup.encrypt(snapshot(), secret)
        assertTrue(secret.all { it == '\u0000' })
        assertFalse(encrypted.contains("verified owner note"))
        val restoreSecret = "a-long-test-passphrase".toCharArray()
        val restored = EncryptedKnowledgeBackup.decrypt(encrypted, restoreSecret)
        assertTrue(restoreSecret.all { it == '\u0000' })
        assertTrue(restored.contains("verified owner note"))
    }

    @Test fun clearsPassphraseWhenInitialValidationFails() {
        val shortSecret = "too-short".toCharArray()
        assertFalse(runCatching { EncryptedKnowledgeBackup.encrypt(snapshot(), shortSecret) }.isSuccess)
        assertTrue(shortSecret.all { it == '\u0000' })
        val decryptSecret = "bad".toCharArray()
        assertFalse(runCatching { EncryptedKnowledgeBackup.decrypt("{}", decryptSecret) }.isSuccess)
        assertTrue(decryptSecret.all { it == '\u0000' })
    }

    @Test fun rejectsWrongPassphraseAndTamperedCiphertext() {
        val encrypted = EncryptedKnowledgeBackup.encrypt(snapshot(), "a-long-test-passphrase".toCharArray())
        assertFalse(runCatching { EncryptedKnowledgeBackup.decrypt(encrypted, "another-long-passphrase".toCharArray()) }.isSuccess)
        val tampered = JSONObject(encrypted).put("ciphertext", JSONObject(encrypted).getString("ciphertext").dropLast(4) + "AAAA").toString()
        assertFalse(runCatching { EncryptedKnowledgeBackup.decrypt(tampered, "a-long-test-passphrase".toCharArray()) }.isSuccess)
    }

    @Test fun rejectsContentDigestMismatchBeforeExport() {
        val bad = JSONObject(snapshot())
        bad.getJSONArray("knowledge").getJSONObject(0).put("content_sha256", "0".repeat(64))
        assertFalse(runCatching { EncryptedKnowledgeBackup.encrypt(bad.toString(), "a-long-test-passphrase".toCharArray()) }.isSuccess)
    }

    @Test fun rejectsBrokenJournalHashChainBeforeExportOrRestore() {
        val broken = JSONObject(snapshot())
        val event = broken.getJSONArray("journal").getJSONObject(0)
        event.put("event_hash", "f".repeat(64))
        assertFalse(runCatching {
            EncryptedKnowledgeBackup.encrypt(broken.toString(), "a-long-test-passphrase".toCharArray())
        }.isSuccess)
    }

    @Test fun acceptsRetainedKnowledgeWhenOlderJournalEntriesWerePruned() {
        val oldContent = "old entry no longer retained"
        val currentContent = "current retained entry"
        val oldDigest = digest(oldContent)
        val currentDigest = digest(currentContent)
        val firstTime = 1_800_000_000L
        val secondTime = firstTime + 1
        val firstHash = KnowledgeJournalIntegrity.digest(
            1, "note-old", "knowledge_added", "owner", oldDigest,
            KnowledgeJournalIntegrity.GENESIS, firstTime
        )
        val secondHash = KnowledgeJournalIntegrity.digest(
            2, "note-current", "knowledge_added", "owner", currentDigest,
            firstHash, secondTime
        )
        val retainedSnapshot = JSONObject()
            .put("schema_version", 1)
            .put("owner_scope", "owner-local")
            .put("created_at", secondTime)
            .put("knowledge", JSONArray().put(JSONObject()
                .put("id", "note-current")
                .put("content", currentContent)
                .put("content_sha256", currentDigest)))
            .put("journal", JSONArray()
                .put(JSONObject()
                    .put("sequence", 1).put("entry_id", "note-old")
                    .put("event_type", "knowledge_added").put("source_id", "owner")
                    .put("content_sha256", oldDigest)
                    .put("previous_hash", KnowledgeJournalIntegrity.GENESIS)
                    .put("event_hash", firstHash).put("created_at", firstTime))
                .put(JSONObject()
                    .put("sequence", 2).put("entry_id", "note-current")
                    .put("event_type", "knowledge_added").put("source_id", "owner")
                    .put("content_sha256", currentDigest)
                    .put("previous_hash", firstHash)
                    .put("event_hash", secondHash).put("created_at", secondTime)))
        assertTrue(EncryptedKnowledgeBackup.encrypt(
            retainedSnapshot.toString(), "a-long-test-passphrase".toCharArray()
        ).isNotBlank())
    }

    @Test fun rejectsExportedKnowledgeWithoutJournalProof() {
        val broken = JSONObject(snapshot())
        val event = broken.getJSONArray("journal").getJSONObject(0)
        event.put("entry_id", "different-entry")
        event.put("event_hash", KnowledgeJournalIntegrity.digest(
            1, "different-entry", "knowledge_added", "owner", digest("verified owner note"),
            KnowledgeJournalIntegrity.GENESIS, 1_800_000_000L
        ))
        assertFalse(runCatching {
            EncryptedKnowledgeBackup.encrypt(broken.toString(), "a-long-test-passphrase".toCharArray())
        }.isSuccess)
    }

    @Test fun rejectsJournalEntryThatDoesNotMatchExportedKnowledge() {
        val broken = JSONObject(snapshot())
        val event = broken.getJSONArray("journal").getJSONObject(0)
        val mismatchedDigest = "c".repeat(64)
        event.put("content_sha256", mismatchedDigest)
        event.put("event_hash", KnowledgeJournalIntegrity.digest(
            1, "note-1", "knowledge_added", "owner", mismatchedDigest,
            KnowledgeJournalIntegrity.GENESIS, 1_800_000_000L
        ))
        assertFalse(runCatching {
            EncryptedKnowledgeBackup.encrypt(broken.toString(), "a-long-test-passphrase".toCharArray())
        }.isSuccess)
    }

    @Test fun conflictResolverNeverSilentlyOverwritesDifferentLocalKnowledge() {
        val same = "a".repeat(64)
        val remote = "b".repeat(64)
        assertEquals(KnowledgeConflictResolver.Decision.NO_CHANGE,
            KnowledgeConflictResolver.decide(KnowledgeConflictResolver.Input(same, same, true, 10, 11)))
        assertEquals(KnowledgeConflictResolver.Decision.IMPORT_UNTRUSTED,
            KnowledgeConflictResolver.decide(KnowledgeConflictResolver.Input(null, remote, false, null, 11)))
        assertEquals(KnowledgeConflictResolver.Decision.QUARANTINE_CONFLICT,
            KnowledgeConflictResolver.decide(KnowledgeConflictResolver.Input(same, remote, true, 10, 11)))
    }

    @Test fun journalRecoveryReturnsOnlyContiguousVerifiedPrefix() {
        val contentDigest = "b".repeat(64)
        val firstHash = KnowledgeJournalIntegrity.digest(1, "e1", "knowledge_added", "owner", contentDigest,
            KnowledgeJournalIntegrity.GENESIS, 100)
        val first = KnowledgeJournalRecord(1, "e1", "knowledge_added", "owner", contentDigest,
            KnowledgeJournalIntegrity.GENESIS, firstHash, 100)
        val second = KnowledgeJournalRecord(2, "e2", "learning_candidate", "owner", contentDigest,
            firstHash, "0".repeat(64), 101)
        val recovered = KnowledgeJournalRecovery.recover(listOf(first, second))
        assertEquals(listOf(first), recovered.verifiedPrefix)
        assertEquals(1, recovered.rejectedTailCount)
        assertEquals(firstHash, recovered.lastVerifiedHash)

        val secondValidHash = KnowledgeJournalIntegrity.digest(2, "e2", "learning_candidate", "owner",
            contentDigest, firstHash, 101)
        val secondValid = KnowledgeJournalRecord(2, "e2", "learning_candidate", "owner", contentDigest,
            firstHash, secondValidHash, 101)
        val reordered = KnowledgeJournalRecovery.recover(listOf(secondValid, first))
        assertTrue(reordered.verifiedPrefix.isEmpty())
        assertEquals(2, reordered.rejectedTailCount)
    }
}
