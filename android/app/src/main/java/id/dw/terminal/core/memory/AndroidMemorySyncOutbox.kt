package id.dw.terminal.core.memory

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.UUID

internal data class SyncableTaskStatus(val taskId: String, val state: String, val updatedAt: Long)

internal interface MemorySyncTransport {
    fun memorySyncState(): JSONObject
    fun uploadMemoryEvents(events: JSONArray): JSONObject
    fun fetchMemoryEvents(after: Long, limit: Int = 50): JSONObject
}

internal data class MemorySyncRunReport(
    val uploaded: Int,
    val downloaded: Int,
    val pending: Long,
    val downloadCursor: Long,
    val moreDownloadsAvailable: Boolean,
    val tombstoneReconciliationRequired: Boolean
) {
    fun render(): String = buildString {
        append("memory_sync schema=1 uploaded=").append(uploaded)
        append(" downloaded=").append(downloaded)
        append(" pending=").append(pending)
        append(" cursor=").append(downloadCursor)
        append(" more=").append(moreDownloadsAvailable)
        append(" tombstone_reconciliation_required=").append(tombstoneReconciliationRequired)
        append("\nRemote events are stored as metadata only; no local task state or trusted knowledge is overwritten.")
    }
}

/** Transactional, metadata-only Android outbox/inbox. */
internal class AndroidMemorySyncOutbox(context: Context) :
    SQLiteOpenHelper(context.applicationContext, DATABASE_NAME, null, DATABASE_VERSION) {

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE sync_outbox (" +
                "event_id TEXT PRIMARY KEY NOT NULL," +
                "installation_id TEXT NOT NULL," +
                "local_sequence INTEGER NOT NULL," +
                "digest TEXT NOT NULL," +
                "envelope_json TEXT NOT NULL," +
                "source_fingerprint TEXT NOT NULL UNIQUE," +
                "state TEXT NOT NULL CHECK(state IN ('pending','uploaded'))," +
                "server_sequence INTEGER UNIQUE," +
                "created_at INTEGER NOT NULL," +
                "UNIQUE(installation_id,local_sequence))"
        )
        db.execSQL(
            "CREATE TABLE sync_inbox (" +
                "event_id TEXT PRIMARY KEY NOT NULL," +
                "installation_id TEXT NOT NULL," +
                "digest TEXT NOT NULL," +
                "envelope_json TEXT NOT NULL," +
                "server_sequence INTEGER NOT NULL UNIQUE," +
                "received_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE TABLE sync_cursors (installation_id TEXT PRIMARY KEY NOT NULL,download_cursor INTEGER NOT NULL CHECK(download_cursor>=0),updated_at INTEGER NOT NULL)")
        db.execSQL("CREATE TABLE sync_journal (sequence INTEGER PRIMARY KEY NOT NULL,kind TEXT NOT NULL,payload_json TEXT NOT NULL,previous_hash TEXT NOT NULL,event_hash TEXT NOT NULL UNIQUE,created_at INTEGER NOT NULL)")
        db.execSQL("CREATE TRIGGER sync_journal_no_update BEFORE UPDATE ON sync_journal BEGIN SELECT RAISE(ABORT,'sync journal is append-only'); END")
        db.execSQL("CREATE TRIGGER sync_journal_no_delete BEFORE DELETE ON sync_journal BEGIN SELECT RAISE(ABORT,'sync journal is append-only'); END")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        if (oldVersion < 1) onCreate(db)
    }

    fun enqueueTaskStatuses(installationId: String, tasks: List<SyncableTaskStatus>): Int {
        require(installationId.matches(Regex("[A-Za-z0-9_-]{1,96}")))
        require(tasks.size <= MAX_TASKS_PER_PASS)
        val db = writableDatabase
        var added = 0
        db.beginTransaction()
        try {
            check(verifyJournal(db)) { "Memory sync journal integrity failed." }
            tasks.sortedBy { it.updatedAt }.forEach { task ->
                require(task.taskId.isNotBlank() && task.taskId.length <= 128)
                val status = when (task.state) {
                    "COMPLETED" -> "completed"
                    "BLOCKED", "FAILED", "CANCELLED" -> "blocked"
                    else -> "planned"
                }
                val opaqueTaskId = "task-" + sha256(task.taskId.toByteArray(Charsets.UTF_8)).take(16)
                val fingerprint = sha256("$installationId|$opaqueTaskId|$status|${task.updatedAt}".toByteArray(Charsets.UTF_8))
                val exists = db.query("sync_outbox", arrayOf("event_id"), "source_fingerprint=?", arrayOf(fingerprint), null, null, null, "1")
                    .use { it.moveToFirst() }
                if (exists) return@forEach
                val outboxCount = db.rawQuery("SELECT COUNT(*) FROM sync_outbox", null)
                    .use { cursor -> cursor.moveToFirst(); cursor.getLong(0) }
                require(outboxCount < MAX_OUTBOX_EVENTS) { "Memory sync outbox reached its retention bound." }
                val sequence = db.rawQuery(
                    "SELECT COALESCE(MAX(local_sequence),0)+1 FROM sync_outbox WHERE installation_id=?",
                    arrayOf(installationId)
                ).use { cursor -> cursor.moveToFirst(); cursor.getLong(0) }
                val eventId = UUID.nameUUIDFromBytes(fingerprint.toByteArray(Charsets.UTF_8)).toString()
                val envelope = MemorySyncContract.createEnvelope(
                    eventId, installationId, sequence, "engineering_task",
                    JSONObject().put("task_id", opaqueTaskId).put("status", status)
                )
                val encoded = MemorySyncContract.canonicalJson(envelope)
                val values = ContentValues().apply {
                    put("event_id", eventId); put("installation_id", installationId)
                    put("local_sequence", sequence); put("digest", envelope.getString("digest"))
                    put("envelope_json", encoded); put("source_fingerprint", fingerprint)
                    put("state", "pending"); put("created_at", System.currentTimeMillis())
                }
                db.insertOrThrow("sync_outbox", null, values)
                appendJournal(db, "sync_outbox_enqueued", JSONObject().put("event_id", eventId).put("digest", envelope.getString("digest")))
                added += 1
            }
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
        return added
    }

    fun pending(installationId: String, limit: Int = MAX_UPLOAD_BATCH): JSONArray {
        require(limit in 1..MAX_UPLOAD_BATCH)
        val result = JSONArray()
        readableDatabase.query(
            "sync_outbox", arrayOf("envelope_json"), "installation_id=? AND state='pending'",
            arrayOf(installationId), null, null, "local_sequence ASC", limit.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val envelope = JSONObject(cursor.getString(0))
                MemorySyncContract.validateEnvelope(envelope)
                result.put(envelope)
            }
        }
        return result
    }

    fun markUploaded(installationId: String, submitted: JSONArray, acknowledgement: JSONObject): Int {
        require(submitted.length() in 1..MAX_UPLOAD_BATCH)
        val accepted = acknowledgement.optJSONArray("accepted") ?: error("Memory sync accepted list is missing.")
        val rejected = acknowledgement.optJSONArray("rejected") ?: JSONArray()
        val submittedIds = linkedSetOf<String>()
        for (index in 0 until submitted.length()) {
            val event = submitted.getJSONObject(index)
            MemorySyncContract.validateEnvelope(event)
            require(event.getString("installation_id") == installationId)
            require(submittedIds.add(event.getString("event_id")))
        }
        val seen = linkedSetOf<String>()
        val acceptedRows = mutableListOf<Pair<String, Long>>()
        val sequences = linkedSetOf<Long>()
        for (index in 0 until accepted.length()) {
            val item = accepted.getJSONObject(index)
            val id = item.optString("event_id")
            val sequence = item.opt("server_sequence")
            require(id in submittedIds && seen.add(id))
            require(sequence is Int || sequence is Long)
            val serverSequence = (sequence as Number).toLong()
            require(serverSequence > 0 && sequences.add(serverSequence))
            acceptedRows += id to serverSequence
        }
        for (index in 0 until rejected.length()) {
            val item = rejected.getJSONObject(index)
            val id = item.optString("event_id")
            require(id in submittedIds && seen.add(id))
            require(item.optString("code").matches(Regex("[a-z0-9_]{1,64}")))
        }
        require(seen == submittedIds) { "Upload acknowledgement omitted one or more events." }

        val db = writableDatabase
        db.beginTransaction()
        try {
            check(verifyJournal(db)) { "Memory sync journal integrity failed." }
            acceptedRows.forEach { (id, sequence) ->
                val existing = db.query(
                    "sync_outbox", arrayOf("state", "server_sequence"),
                    "event_id=? AND installation_id=?", arrayOf(id, installationId),
                    null, null, null, "1"
                ).use { cursor ->
                    if (!cursor.moveToFirst()) null else cursor.getString(0) to if (cursor.isNull(1)) null else cursor.getLong(1)
                } ?: error("Acknowledged event is missing from the local outbox.")
                if (existing.first == "uploaded") {
                    require(existing.second == sequence) { "Uploaded event server sequence changed." }
                } else {
                    val values = ContentValues().apply { put("state", "uploaded"); put("server_sequence", sequence) }
                    check(db.update("sync_outbox", values, "event_id=? AND installation_id=? AND state='pending'", arrayOf(id, installationId)) == 1)
                    appendJournal(db, "sync_outbox_uploaded", JSONObject().put("event_id", id).put("server_sequence", sequence))
                }
            }
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
        return acceptedRows.size
    }

    fun downloadCursor(installationId: String): Long =
        readableDatabase.query("sync_cursors", arrayOf("download_cursor"), "installation_id=?", arrayOf(installationId), null, null, null, "1")
            .use { if (it.moveToFirst()) it.getLong(0) else 0L }

    fun applyDownloadedPage(installationId: String, events: JSONArray, expectedCursor: Long, newCursor: Long): Boolean {
        require(expectedCursor >= 0 && newCursor >= expectedCursor && events.length() <= MAX_DOWNLOAD_PAGE)
        val normalized = mutableListOf<Triple<Long, JSONObject, String>>()
        var previous = expectedCursor
        for (index in 0 until events.length()) {
            val item = events.getJSONObject(index)
            val sequence = item.opt("server_sequence")
            require(sequence is Int || sequence is Long)
            val serverSequence = (sequence as Number).toLong()
            require(serverSequence > previous)
            val envelope = item.opt("envelope") as? JSONObject ?: error("Downloaded memory event is missing its envelope.")
            MemorySyncContract.validateEnvelope(envelope)
            normalized += Triple(serverSequence, envelope, MemorySyncContract.canonicalJson(envelope))
            previous = serverSequence
        }
        require(if (normalized.isEmpty()) newCursor == expectedCursor else normalized.last().first == newCursor)

        val db = writableDatabase
        db.beginTransaction()
        try {
            check(verifyJournal(db)) { "Memory sync journal integrity failed." }
            val current = db.query("sync_cursors", arrayOf("download_cursor"), "installation_id=?", arrayOf(installationId), null, null, null, "1")
                .use { if (it.moveToFirst()) it.getLong(0) else 0L }
            if (current != expectedCursor) {
                if (current == newCursor) {
                    val inboxCount = db.rawQuery("SELECT COUNT(*) FROM sync_inbox", null)
                .use { cursor -> cursor.moveToFirst(); cursor.getLong(0) }
            require(inboxCount + normalized.size <= MAX_INBOX_EVENTS) {
                "Memory sync inbox reached its retention bound."
            }
            normalized.forEach { (sequence, envelope, encoded) ->
                        val stored = db.query("sync_inbox", arrayOf("digest", "envelope_json", "server_sequence"),
                            "event_id=?", arrayOf(envelope.getString("event_id")), null, null, null, "1")
                            .use { cursor -> if (!cursor.moveToFirst()) null else Triple(cursor.getString(0), cursor.getString(1), cursor.getLong(2)) }
                        require(stored == Triple(envelope.getString("digest"), encoded, sequence)) {
                            "Downloaded replay does not match the committed page."
                        }
                    }
                    db.setTransactionSuccessful()
                    return false
                }
                error("Memory sync cursor changed; refresh state before retrying.")
            }
            normalized.forEach { (sequence, envelope, encoded) ->
                val id = envelope.getString("event_id")
                val values = ContentValues().apply {
                    put("event_id", id); put("installation_id", installationId)
                    put("digest", envelope.getString("digest")); put("envelope_json", encoded)
                    put("server_sequence", sequence); put("received_at", System.currentTimeMillis())
                }
                db.insertOrThrow("sync_inbox", null, values)
                appendJournal(db, "sync_remote_event_received", JSONObject().put("event_id", id)
                    .put("server_sequence", sequence).put("digest", envelope.getString("digest")))
            }
            val cursorValues = ContentValues().apply {
                put("installation_id", installationId); put("download_cursor", newCursor)
                put("updated_at", System.currentTimeMillis())
            }
            db.insertWithOnConflict("sync_cursors", null, cursorValues, SQLiteDatabase.CONFLICT_REPLACE)
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
        return true
    }

    fun status(installationId: String): Map<String, Long> {
        val result = linkedMapOf("pending" to 0L, "uploaded" to 0L, "downloaded" to 0L, "cursor" to downloadCursor(installationId))
        readableDatabase.rawQuery("SELECT state,COUNT(*) FROM sync_outbox WHERE installation_id=? GROUP BY state", arrayOf(installationId))
            .use { cursor -> while (cursor.moveToNext()) result[cursor.getString(0)] = cursor.getLong(1) }
        readableDatabase.rawQuery("SELECT COUNT(*) FROM sync_inbox WHERE installation_id=?", arrayOf(installationId))
            .use { cursor -> if (cursor.moveToFirst()) result["downloaded"] = cursor.getLong(0) }
        return result
    }

    fun verifyJournal(): Boolean = verifyJournal(readableDatabase)

    private fun appendJournal(db: SQLiteDatabase, kind: String, payload: JSONObject) {
        val journalCount = db.rawQuery("SELECT COUNT(*) FROM sync_journal", null)
            .use { cursor -> cursor.moveToFirst(); cursor.getLong(0) }
        require(journalCount < MAX_JOURNAL_RECORDS) { "Memory sync journal reached its retention bound." }
        val previous = db.rawQuery("SELECT event_hash FROM sync_journal ORDER BY sequence DESC LIMIT 1", null)
            .use { if (it.moveToFirst()) it.getString(0) else GENESIS }
        val sequence = db.rawQuery("SELECT COALESCE(MAX(sequence),0)+1 FROM sync_journal", null)
            .use { it.moveToFirst(); it.getLong(0) }
        val createdAt = System.currentTimeMillis()
        val encoded = MemorySyncContract.canonicalJson(payload)
        val digest = sha256("$previous\n$createdAt\n$kind\n$encoded".toByteArray(Charsets.UTF_8))
        val values = ContentValues().apply {
            put("sequence", sequence); put("kind", kind); put("payload_json", encoded)
            put("previous_hash", previous); put("event_hash", digest); put("created_at", createdAt)
        }
        db.insertOrThrow("sync_journal", null, values)
    }

    private fun verifyJournal(db: SQLiteDatabase): Boolean {
        var previous = GENESIS
        var expectedSequence = 1L
        db.query("sync_journal", arrayOf("sequence", "kind", "payload_json", "previous_hash", "event_hash", "created_at"),
            null, null, null, null, "sequence ASC").use { cursor ->
            while (cursor.moveToNext()) {
                val sequence = cursor.getLong(0)
                val kind = cursor.getString(1)
                val payload = cursor.getString(2)
                val storedPrevious = cursor.getString(3)
                val storedHash = cursor.getString(4)
                val createdAt = cursor.getLong(5)
                if (sequence != expectedSequence || storedPrevious != previous) return false
                val expected = sha256("$previous\n$createdAt\n$kind\n$payload".toByteArray(Charsets.UTF_8))
                if (expected != storedHash) return false
                previous = storedHash
                expectedSequence += 1
            }
        }
        return true
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    companion object {
        private const val DATABASE_NAME = "dw_memory_sync_v1.db"
        private const val DATABASE_VERSION = 1
        private const val MAX_TASKS_PER_PASS = 500
        private const val MAX_UPLOAD_BATCH = 100
        private const val MAX_DOWNLOAD_PAGE = 50
        private const val MAX_OUTBOX_EVENTS = 100_000
        private const val MAX_INBOX_EVENTS = 100_000
        private const val MAX_JOURNAL_RECORDS = 200_000
        private val GENESIS = "0".repeat(64)
    }
}

internal object MemorySyncCoordinator {
    const val MAX_DOWNLOAD_PAGES = 10
    private const val DOWNLOAD_PAGE_SIZE = 50

    fun runOnce(
        transport: MemorySyncTransport,
        outbox: AndroidMemorySyncOutbox,
        installationId: String,
        tasks: List<SyncableTaskStatus>
    ): MemorySyncRunReport {
        check(outbox.verifyJournal()) { "Memory sync journal integrity failed; synchronization is blocked." }
        val state = transport.memorySyncState()
        val cutoff = state.getLong("tombstone_through_server_sequence")
        val cursor = outbox.downloadCursor(installationId)
        if (cutoff > cursor) {
            val status = outbox.status(installationId)
            return MemorySyncRunReport(0, 0, status["pending"] ?: 0L, cursor, false, true)
        }
        outbox.enqueueTaskStatuses(installationId, tasks)
        val pending = outbox.pending(installationId)
        var uploaded = 0
        if (pending.length() > 0) {
            val acknowledgement = transport.uploadMemoryEvents(pending)
            uploaded = outbox.markUploaded(installationId, pending, acknowledgement)
        }
        var current = outbox.downloadCursor(installationId)
        var downloaded = 0
        var more = false
        repeat(MAX_DOWNLOAD_PAGES) { pageNumber ->
            val page = transport.fetchMemoryEvents(current, DOWNLOAD_PAGE_SIZE)
            if (page.getLong("tombstone_through_server_sequence") > current) {
                return MemorySyncRunReport(uploaded, downloaded, outbox.status(installationId)["pending"] ?: 0L,
                    outbox.downloadCursor(installationId), false, true)
            }
            val events = page.getJSONArray("events")
            val nextCursor = page.getLong("next_cursor")
            val hasMore = page.getBoolean("has_more")
            if (events.length() == 0) {
                require(nextCursor == current && !hasMore) { "Memory sync pagination did not advance." }
                return MemorySyncRunReport(uploaded, downloaded, outbox.status(installationId)["pending"] ?: 0L,
                    current, false, false)
            }
            require(nextCursor > current) { "Memory sync pagination did not advance." }
            if (outbox.applyDownloadedPage(installationId, events, current, nextCursor)) downloaded += events.length()
            current = nextCursor
            if (!hasMore) {
                return MemorySyncRunReport(uploaded, downloaded, outbox.status(installationId)["pending"] ?: 0L,
                    current, false, false)
            }
            more = pageNumber + 1 == MAX_DOWNLOAD_PAGES
        }
        return MemorySyncRunReport(uploaded, downloaded, outbox.status(installationId)["pending"] ?: 0L,
            current, more, false)
    }
}
