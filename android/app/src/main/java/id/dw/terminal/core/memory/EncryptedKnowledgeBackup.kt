package id.dw.terminal.core.memory

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64
import javax.crypto.Cipher
import javax.crypto.SecretKeyFactory
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.PBEKeySpec
import javax.crypto.spec.SecretKeySpec

/** Portable authenticated backup codec. Passphrase is supplied only by secure app UI. */
object EncryptedKnowledgeBackup {
    private const val SCHEMA = 1
    private const val ITERATIONS = 210_000
    private const val MAX_BYTES = 2 * 1024 * 1024
    private const val PREFIX = "dw-knowledge-backup:v1"

    fun encrypt(snapshotJson: String, passphrase: CharArray): String {
        try {
            require(passphrase.size in 12..256)
            require(snapshotJson.toByteArray(Charsets.UTF_8).size in 2..MAX_BYTES)
            val plain = canonicalizeAndValidate(JSONObject(snapshotJson)).toByteArray(Charsets.UTF_8)
            val salt = ByteArray(16).also(SecureRandom()::nextBytes)
            val nonce = ByteArray(12).also(SecureRandom()::nextBytes)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.ENCRYPT_MODE, derive(passphrase, salt), GCMParameterSpec(128, nonce))
            cipher.updateAAD(aad())
            val encrypted = cipher.doFinal(plain)
            return JSONObject().put("format", PREFIX).put("schema_version", SCHEMA)
                .put("kdf", "PBKDF2WithHmacSHA256").put("iterations", ITERATIONS)
                .put("salt", Base64.getEncoder().encodeToString(salt))
                .put("nonce", Base64.getEncoder().encodeToString(nonce))
                .put("ciphertext", Base64.getEncoder().encodeToString(encrypted)).toString()
        } finally { passphrase.fill('\u0000') }
    }

    fun decrypt(envelopeJson: String, passphrase: CharArray): String {
        try {
            require(passphrase.size in 12..256)
            require(envelopeJson.toByteArray(Charsets.UTF_8).size <= MAX_BYTES + 16_384)
            val env = JSONObject(envelopeJson)
            require(env.length() == 7 && env.getString("format") == PREFIX &&
                env.getInt("schema_version") == SCHEMA && env.getString("kdf") == "PBKDF2WithHmacSHA256" &&
                env.getInt("iterations") == ITERATIONS)
            val salt = Base64.getDecoder().decode(env.getString("salt"))
            val nonce = Base64.getDecoder().decode(env.getString("nonce"))
            val ciphertext = Base64.getDecoder().decode(env.getString("ciphertext"))
            require(salt.size == 16 && nonce.size == 12 && ciphertext.size in 17..(MAX_BYTES + 16))
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, derive(passphrase, salt), GCMParameterSpec(128, nonce))
            cipher.updateAAD(aad())
            val plain = cipher.doFinal(ciphertext)
            require(plain.size <= MAX_BYTES)
            val decoded = String(plain, Charsets.UTF_8)
            val canonical = canonicalizeAndValidate(JSONObject(decoded))
            require(MessageDigest.isEqual(canonical.toByteArray(Charsets.UTF_8), plain))
            return canonical
        } finally { passphrase.fill('\u0000') }
    }

    private fun derive(passphrase: CharArray, salt: ByteArray): SecretKeySpec {
        val spec = PBEKeySpec(passphrase, salt, ITERATIONS, 256)
        return try {
            val bytes = SecretKeyFactory.getInstance("PBKDF2WithHmacSHA256").generateSecret(spec).encoded
            try { SecretKeySpec(bytes, "AES") } finally { bytes.fill(0) }
        } finally { spec.clearPassword() }
    }

    private fun canonicalizeAndValidate(root: JSONObject): String {
        require(root.length() == 5 && root.optInt("schema_version", -1) == SCHEMA)
        require(root.optString("owner_scope").matches(Regex("[A-Za-z0-9._:-]{1,96}")))
        require(root.optLong("created_at", 0L) > 0)
        val knowledge = root.optJSONArray("knowledge") ?: JSONArray()
        val journal = root.optJSONArray("journal") ?: JSONArray()
        require(root.has("knowledge") && root.has("journal") && knowledge.length() <= 10_000 && journal.length() <= 10_000)
        for (i in 0 until knowledge.length()) {
            val item = knowledge.getJSONObject(i)
            val content = item.optString("content")
            require(content.length <= 20_000)
            require(item.optString("id").matches(Regex("[A-Za-z0-9._:-]{1,96}")))
            require(item.optString("content_sha256") == sha256(content))
        }
        val journalRecords = mutableListOf<KnowledgeJournalRecord>()
        for (i in 0 until journal.length()) {
            val item = journal.getJSONObject(i)
            require(item.length() == 8)
            journalRecords += KnowledgeJournalRecord(
                sequence = item.getLong("sequence"),
                entryId = item.getString("entry_id"),
                eventType = item.getString("event_type"),
                sourceId = item.getString("source_id"),
                contentSha256 = item.getString("content_sha256"),
                previousHash = item.getString("previous_hash"),
                eventHash = item.getString("event_hash"),
                createdAt = item.getLong("created_at")
            )
        }
        val recovery = KnowledgeJournalRecovery.recover(journalRecords)
        require(recovery.rejectedTailCount == 0 && recovery.verifiedPrefix.size == journalRecords.size) {
            "Backup knowledge journal is not a complete verified hash chain."
        }
        val knowledgeDigests = (0 until knowledge.length()).associate { index ->
            val item = knowledge.getJSONObject(index)
            item.getString("id") to item.getString("content_sha256")
        }
        require(knowledgeDigests.size == knowledge.length()) { "Backup contains duplicate knowledge identifiers." }
        val journalKnowledge = journalRecords
            .filter { it.eventType == "knowledge_added" }
            .associate { it.entryId to it.contentSha256 }
        knowledgeDigests.forEach { (entryId, digest) ->
            require(journalKnowledge[entryId] == digest) {
                "Exported knowledge is not backed by a matching journal event."
            }
        }
        return canonical(root)
    }

    private fun canonical(value: Any): String = when (value) {
        is JSONObject -> value.keys().asSequence().toList().sorted().joinToString(",", "{", "}") { key ->
            JSONObject.quote(key) + ":" + canonical(value.get(key))
        }
        is JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { canonical(value.get(it)) }
        JSONObject.NULL -> "null"
        is String -> JSONObject.quote(value)
        is Number, is Boolean -> value.toString()
        else -> throw IllegalArgumentException("Unsupported backup JSON value.")
    }

    private fun sha256(value: String): String = MessageDigest.getInstance("SHA-256")
        .digest(value.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private fun aad() = "$PREFIX|schema=$SCHEMA|kdf=PBKDF2WithHmacSHA256|iterations=$ITERATIONS".toByteArray(Charsets.UTF_8)
}

/** Never overwrites local trusted knowledge with a conflicting remote snapshot. */
object KnowledgeConflictResolver {
    enum class Decision { NO_CHANGE, IMPORT_UNTRUSTED, QUARANTINE_CONFLICT }
    data class Input(val localDigest: String?, val remoteDigest: String, val localTrusted: Boolean,
                     val localUpdatedAt: Long?, val remoteUpdatedAt: Long)

    fun decide(input: Input): Decision {
        require(input.remoteDigest.matches(Regex("[0-9a-f]{64}")))
        require(input.localDigest == null || input.localDigest.matches(Regex("[0-9a-f]{64}")))
        require(input.remoteUpdatedAt > 0 && (input.localUpdatedAt == null || input.localUpdatedAt > 0))
        if (input.localDigest == input.remoteDigest) return Decision.NO_CHANGE
        if (input.localDigest == null) return Decision.IMPORT_UNTRUSTED
        return Decision.QUARANTINE_CONFLICT
    }
}

/** Recover only a contiguous verified prefix; the rejected tail is quarantined, never replayed. */
object KnowledgeJournalRecovery {
    data class Result(val verifiedPrefix: List<KnowledgeJournalRecord>, val rejectedTailCount: Int, val lastVerifiedHash: String)

    fun recover(records: List<KnowledgeJournalRecord>): Result {
        require(records.size <= 100_000)
        val prefix = mutableListOf<KnowledgeJournalRecord>()
        var previous = KnowledgeJournalIntegrity.GENESIS
        var sequence = 1L
        for (record in records) {
            if (record.sequence != sequence || record.previousHash != previous) break
            val expected = runCatching {
                KnowledgeJournalIntegrity.digest(record.sequence, record.entryId, record.eventType,
                    record.sourceId, record.contentSha256, record.previousHash, record.createdAt)
            }.getOrNull() ?: break
            if (!MessageDigest.isEqual(expected.toByteArray(Charsets.US_ASCII),
                    record.eventHash.toByteArray(Charsets.US_ASCII))) break
            prefix += record
            previous = record.eventHash
            sequence += 1
        }
        return Result(prefix.toList(), records.size - prefix.size, previous)
    }
}
