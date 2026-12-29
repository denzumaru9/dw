package id.dw.terminal.core.memory

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MemorySyncOutboxInstrumentedTest {
    private val installationId = "dw-android-00000000-0000-4000-8000-000000000010"

    private fun newOutbox(context: Context): AndroidMemorySyncOutbox {
        context.deleteDatabase("dw_memory_sync_v1.db")
        return AndroidMemorySyncOutbox(context)
    }

    private class FakeTransport(
        var tombstoneCutoff: Long = 0,
        var rejectUploads: Boolean = false
    ) : MemorySyncTransport {
        var uploaded = JSONArray()
        override fun memorySyncState() = JSONObject()
            .put("schema_version", 1)
            .put("last_accepted_local_sequence", 0)
            .put("last_delivered_server_sequence", 0)
            .put("tombstone_through_server_sequence", tombstoneCutoff)

        override fun uploadMemoryEvents(events: JSONArray): JSONObject {
            val accepted = JSONArray()
            val rejected = JSONArray()
            val acceptedEvents = JSONArray()
            for (index in 0 until events.length()) {
                val event = events.getJSONObject(index)
                if (rejectUploads) {
                    rejected.put(JSONObject().put("event_id", event.getString("event_id")).put("code", "contract_rejected"))
                } else {
                    accepted.put(JSONObject().put("event_id", event.getString("event_id")).put("server_sequence", accepted.length() + 1))
                    acceptedEvents.put(event)
                }
            }
            uploaded = acceptedEvents
            return JSONObject().put("accepted", accepted).put("rejected", rejected)
        }

        override fun fetchMemoryEvents(after: Long, limit: Int): JSONObject {
            val result = JSONArray()
            for (index in 0 until uploaded.length()) {
                val sequence = index + 1L
                if (sequence > after && result.length() < limit) {
                    result.put(JSONObject().put("server_sequence", sequence).put("envelope", uploaded.getJSONObject(index)))
                }
            }
            val next = if (result.length() == 0) after else result.getJSONObject(result.length() - 1).getLong("server_sequence")
            return JSONObject()
                .put("events", result)
                .put("next_cursor", next)
                .put("has_more", false)
                .put("tombstone_through_server_sequence", tombstoneCutoff)
        }
    }

    @Test
    fun explicitSyncUploadsOnlyOpaqueTaskMetadataAndStoresRemoteInboxAtomically() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val outbox = newOutbox(context)
        try {
            val task = SyncableTaskStatus("owner-private-task-reference", "COMPLETED", 1000L)
            val transport = FakeTransport()
            val report = MemorySyncCoordinator.runOnce(transport, outbox, installationId, listOf(task))
            assertEquals(1, report.uploaded)
            assertEquals(1, report.downloaded)
            assertEquals(1L, report.downloadCursor)
            assertFalse(report.tombstoneReconciliationRequired)
            val envelope = transport.uploaded.getJSONObject(0)
            val payload = envelope.getJSONObject("payload")
            assertEquals(setOf("task_id", "status"), payload.keys().asSequence().toSet())
            assertTrue(payload.getString("task_id").startsWith("task-"))
            assertEquals("completed", payload.getString("status"))
            assertFalse(envelope.toString().contains("owner-private-task-reference"))
            val status = outbox.status(installationId)
            assertEquals(0L, status["pending"])
            assertEquals(1L, status["uploaded"])
            assertEquals(1L, status["downloaded"])
            assertTrue(outbox.verifyJournal())
        } finally {
            outbox.close()
            context.deleteDatabase("dw_memory_sync_v1.db")
        }
    }

    @Test
    fun rejectedUploadRemainsPendingAndTombstoneStopsAllSyncWrites() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        val outbox = newOutbox(context)
        try {
            val task = SyncableTaskStatus("task-reference", "COMPLETED", 2000L)
            val rejected = MemorySyncCoordinator.runOnce(
                FakeTransport(rejectUploads = true), outbox, installationId, listOf(task)
            )
            assertEquals(0, rejected.uploaded)
            assertEquals(1L, rejected.pending)

            val blocked = MemorySyncCoordinator.runOnce(
                FakeTransport(tombstoneCutoff = 5), outbox, installationId, listOf(task)
            )
            assertTrue(blocked.tombstoneReconciliationRequired)
            assertEquals(1L, blocked.pending)
            assertEquals(0L, blocked.downloadCursor)
            assertTrue(outbox.verifyJournal())
        } finally {
            outbox.close()
            context.deleteDatabase("dw_memory_sync_v1.db")
        }
    }
}
