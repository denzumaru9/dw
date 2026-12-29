package id.dw.terminal.core.memory

import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.UUID

class MemorySyncContractTest {
    private val installationId = "dw-android-00000000-0000-4000-8000-000000000001"

    @Test
    fun createsCanonicalMetadataOnlyEnvelopeAndVerifiesDigest() {
        val envelope = MemorySyncContract.createEnvelope(
            eventId = "00000000-0000-4000-8000-000000000002",
            installationId = installationId,
            localSequence = 1,
            eventType = "engineering_task",
            payload = JSONObject().put("status", "completed").put("task_id", "task-a1b2c3")
        )
        assertEquals(1, envelope.getInt("schema_version"))
        assertEquals("engineering_task", envelope.getString("event_type"))
        MemorySyncContract.validateEnvelope(envelope)
        assertEquals(
            envelope.getString("digest"),
            MemorySyncContract.createEnvelope(
                eventId = envelope.getString("event_id"),
                installationId = installationId,
                localSequence = 1,
                eventType = "engineering_task",
                payload = JSONObject().put("task_id", "task-a1b2c3").put("status", "completed")
            ).getString("digest")
        )
    }

    @Test
    fun rejectsSourceContentPathsSecretsAndUnsupportedFields() {
        val rejected = listOf(
            JSONObject().put("task_id", "task-a1b2c3").put("status", "completed").put("source_code", "fun main()"),
            JSONObject().put("task_id", "task-a1b2c3").put("status", "completed").put("path", "src/Main.kt"),
            JSONObject().put("task_id", "task-a1b2c3").put("status", "completed").put("token", "not-a-real-token"),
            JSONObject().put("task_id", "task-a1b2c3").put("status", "completed").put("extra", "unapproved")
        )
        rejected.forEach { payload ->
            assertFalse(runCatching {
                MemorySyncContract.createEnvelope(
                    UUID.randomUUID().toString(), installationId, 1, "engineering_task", payload
                )
            }.isSuccess)
        }
    }

    @Test
    fun rejectsTamperedEnvelopeAndInvalidTaskStatus() {
        val envelope = MemorySyncContract.createEnvelope(
            UUID.randomUUID().toString(), installationId, 2, "engineering_task",
            JSONObject().put("task_id", "task-a1b2c3").put("status", "blocked")
        )
        envelope.getJSONObject("payload").put("status", "completed")
        assertFalse(runCatching { MemorySyncContract.validateEnvelope(envelope) }.isSuccess)
        assertFalse(runCatching {
            MemorySyncContract.createEnvelope(
                UUID.randomUUID().toString(), installationId, 3, "engineering_task",
                JSONObject().put("task_id", "task-a1b2c3").put("status", "RUNNING")
            )
        }.isSuccess)
    }

    @Test
    fun acceptsOnlySupportedVerifiedRepairMetadata() {
        val payload = JSONObject()
            .put("task_id", "task-0123456789abcdef")
            .put("failure_fingerprint", "a".repeat(64))
            .put("repair_fingerprint", "b".repeat(64))
            .put("language", "kotlin")
            .put("topic", "testing")
            .put("failure_class", "test_assertion")
            .put("resolution_class", "bounded_repair_passed")
            .put("verified_checks", 3)
        val envelope = MemorySyncContract.createEnvelope(
            UUID.randomUUID().toString(), installationId, 4, "verified_repair_pattern", payload
        )
        MemorySyncContract.validateEnvelope(envelope)
        assertTrue(envelope.getString("digest").matches(Regex("[0-9a-f]{64}")))
    }
}
