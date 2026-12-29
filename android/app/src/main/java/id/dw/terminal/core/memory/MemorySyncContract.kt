package id.dw.terminal.core.memory

import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.UUID

/**
 * Versioned metadata-only contract for optional hosted memory sync.
 * User text, prompts, source code, file paths, database dumps, credentials and
 * raw memory are intentionally outside the allowlist.
 */
object MemorySyncContract {
    const val SCHEMA_VERSION = 1
    const val MAX_PAYLOAD_BYTES = 16_384
    const val MAX_FIELD_LENGTH = 4_096

    private val allowedFields = mapOf(
        "engineering_task" to setOf("task_id", "status", "phase"),
        "validation_result" to setOf("task_id", "passed", "check_id"),
        "phase_acceptance" to setOf("phase", "status"),
        "decision" to setOf("decision_id"),
        "verified_repair_pattern" to setOf(
            "task_id", "failure_fingerprint", "repair_fingerprint",
            "language", "topic", "failure_class", "resolution_class", "verified_checks"
        )
    )
    private val forbiddenKey = Regex(
        "(secret|token|password|credential|private.?key|api.?key|authorization|" +
            "cookie|environment|env_vars?|file.?content|source.?code|sqlite|database|" +
            "memory.?dump|raw.?file|path|prompt|transcript)",
        RegexOption.IGNORE_CASE
    )
    private val sensitiveValue = Regex(
        "(-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|" +
            "\\bBearer\\s+[A-Za-z0-9._~+/=-]{12,}|" +
            "\\b(?:sk|gh[pousr]_[A-Za-z0-9]{12,})\\b)",
        RegexOption.IGNORE_CASE
    )

    fun createEnvelope(
        eventId: String,
        installationId: String,
        localSequence: Long,
        eventType: String,
        payload: JSONObject
    ): JSONObject {
        require(runCatching { UUID.fromString(eventId).toString() == eventId.lowercase() }.getOrDefault(false)) {
            "Event ID must be a canonical UUID."
        }
        require(installationId.matches(Regex("[A-Za-z0-9_-]{1,96}")))
        require(localSequence >= 1)
        require(eventType in allowedFields)
        val clean = validatePayload(eventType, payload)
        val envelope = JSONObject()
            .put("schema_version", SCHEMA_VERSION)
            .put("event_id", eventId.lowercase())
            .put("installation_id", installationId)
            .put("local_sequence", localSequence)
            .put("event_type", eventType)
            .put("payload", clean)
        envelope.put("digest", sha256(canonicalJson(envelope).toByteArray(Charsets.UTF_8)))
        return envelope
    }

    fun validateEnvelope(envelope: JSONObject) {
        val required = setOf("schema_version", "event_id", "installation_id", "local_sequence", "event_type", "payload", "digest")
        require(envelope.keys().asSequence().toSet() == required) { "Memory sync envelope shape is invalid." }
        require(envelope.opt("schema_version") is Int && envelope.getInt("schema_version") == SCHEMA_VERSION)
        require(envelope.opt("event_id") is String)
        require(envelope.opt("installation_id") is String)
        require(envelope.opt("local_sequence") is Long || envelope.opt("local_sequence") is Int)
        require(envelope.opt("event_type") is String)
        require(envelope.opt("payload") is JSONObject)
        require(envelope.opt("digest") is String)
        val expected = createEnvelope(
            eventId = envelope.getString("event_id"),
            installationId = envelope.getString("installation_id"),
            localSequence = envelope.getLong("local_sequence"),
            eventType = envelope.getString("event_type"),
            payload = envelope.getJSONObject("payload")
        )
        require(constantTimeEquals(envelope.getString("digest"), expected.getString("digest"))) {
            "Memory sync envelope digest mismatch."
        }
    }

    fun canonicalJson(value: JSONObject): String {
        return value.keys().asSequence().toList().sorted().joinToString(",", "{", "}") { key ->
            JSONObject.quote(key) + ":" + canonicalValue(value.get(key))
        }
    }

    private fun canonicalValue(value: Any): String = when (value) {
        JSONObject.NULL -> "null"
        is String -> JSONObject.quote(value)
        is Boolean, is Int, is Long -> value.toString()
        is JSONArray -> (0 until value.length()).joinToString(",", "[", "]") { canonicalValue(value.get(it)) }
        is JSONObject -> canonicalJson(value)
        else -> throw IllegalArgumentException("Only deterministic JSON scalar metadata is allowed.")
    }

    private fun validatePayload(eventType: String, payload: JSONObject): JSONObject {
        val allowed = allowedFields[eventType] ?: error("Event type is not approved.")
        require(payload.length() > 0)
        val clean = JSONObject()
        val keys = payload.keys().asSequence().toList()
        require(keys.all { it in allowed && !forbiddenKey.containsMatchIn(it) }) {
            "Payload contains fields outside the approved metadata allowlist."
        }
        keys.sorted().forEach { key ->
            val value = payload.get(key)
            when (value) {
                is String -> {
                    require(value.length <= MAX_FIELD_LENGTH && !sensitiveValue.containsMatchIn(value)) {
                        "Payload contains oversized or sensitive text."
                    }
                    clean.put(key, value)
                }
                is Boolean, is Int, is Long -> clean.put(key, value)
                else -> throw IllegalArgumentException("Payload values must be scalar metadata.")
            }
        }
        when (eventType) {
            "engineering_task", "validation_result" -> {
                require(clean.optString("task_id").matches(Regex("task-[a-z0-9-]{1,64}")))
            }
        }
        when (eventType) {
            "engineering_task" -> {
                require(clean.optString("status") in setOf("planned", "completed", "blocked", "merged"))
                if (clean.has("phase")) {
                    val phase = clean.get("phase")
                    require(phase is Int && phase in 0..30)
                }
            }
            "validation_result" -> {
                require(clean.opt("passed") is Boolean)
                require(clean.optString("check_id").matches(Regex("check-[a-z0-9-]{1,48}")))
            }
            "phase_acceptance" -> {
                val phase = clean.opt("phase")
                require(phase is Int && phase in 0..30)
                require(clean.optString("status") in setOf("accepted", "rejected", "pending"))
            }
            "decision" -> require(clean.optString("decision_id").matches(Regex("decision-[a-z0-9-]{1,48}")))
            "verified_repair_pattern" -> {
                require(clean.optString("task_id").matches(Regex("task-[a-f0-9]{16}")))
                require(clean.optString("failure_fingerprint").matches(Regex("[a-f0-9]{64}")))
                require(clean.optString("repair_fingerprint").matches(Regex("[a-f0-9]{64}")))
                require(clean.optString("language") in setOf("python", "javascript", "typescript", "cpp", "html", "css", "java", "kotlin", "go", "rust", "unknown"))
                require(clean.optString("topic") in setOf("algorithm", "parser", "testing", "compiler", "web", "database", "runtime", "architecture", "other"))
                require(clean.optString("failure_class") in setOf("syntax", "typecheck", "test_assertion", "lint", "build", "quality_gate", "unknown"))
                require(clean.optString("resolution_class") in setOf("bounded_repair_passed", "manual_fix_passed"))
                val count = clean.opt("verified_checks")
                require(count is Int && count in 1..100)
            }
        }
        require(canonicalJson(clean).toByteArray(Charsets.UTF_8).size <= MAX_PAYLOAD_BYTES)
        return clean
    }

    private fun sha256(value: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(value).joinToString("") { "%02x".format(it) }

    private fun constantTimeEquals(left: String, right: String): Boolean {
        if (left.length != right.length) return false
        var difference = 0
        for (index in left.indices) difference = difference or (left[index].code xor right[index].code)
        return difference == 0
    }
}
