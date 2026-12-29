package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteException
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import id.dw.terminal.TokenVault
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DwCoreRuntimeRecoveryTest {
    private lateinit var context: Context

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        TokenVault.clear(context)
        context.deleteDatabase(DATABASE_NAME)
        TokenVault.save(context, "owner-token-for-core-recovery-test-0123456789")
    }

    @After
    fun tearDown() {
        TokenVault.clear(context)
        context.deleteDatabase(DATABASE_NAME)
    }

    @Test
    fun completedReplyPersistsAcrossRuntimeRestart() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val reply = firstRuntime.submit("/status")
        assertEquals("COMPLETED", reply.state)
        assertEquals(reply.assistantText, firstRuntime.history().single().assistantText)
        assertEquals("COMPLETED", checkpointState(reply.taskId))
        val diagnostics = firstRuntime.diagnostics()
        assertEquals(true, diagnostics.ownerSessionActive)
        assertEquals(1, diagnostics.taskCount)
        assertEquals(1, diagnostics.checkpointCount)
        assertEquals(8, diagnostics.eventCount)
        assertEquals("ok", diagnostics.databaseIntegrity.lowercase())
        assertEquals(1, diagnostics.brainSnapshotCount)
        assertEquals(0, diagnostics.brainSnapshotInvalidCount)
        assertEquals(1, diagnostics.brainObjectiveCount)
        assertEquals(1, diagnostics.brainAcceptedObjectiveCount)
        firstRuntime.close()

        val restartedRuntime = DwCoreRuntime(context)
        val restored = restartedRuntime.history().single()
        assertEquals(reply.taskId, restored.taskId)
        assertEquals(reply.assistantText, restored.assistantText)
        assertEquals("COMPLETED", restored.state)
        assertEquals("COMPLETED", checkpointState(reply.taskId))
        val restartedDiagnostics = restartedRuntime.diagnostics()
        assertEquals(1, restartedDiagnostics.brainSnapshotCount)
        assertEquals(0, restartedDiagnostics.brainSnapshotInvalidCount)
        assertEquals(1, restartedDiagnostics.brainAcceptedObjectiveCount)
        restartedRuntime.close()
    }


    @Test
    fun cancellationRequestedBeforeWorkerStartsIsNotLost() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            runtime.prepareSubmission()
            assertTrue(runCatching { runtime.prepareSubmission() }.isFailure)
            runtime.cancelGeneration()
            val reply = runtime.submit("/status")
            assertEquals("CANCELLED", reply.state)
            assertEquals("CANCELLED", runtime.history().single().state)
        } finally {
            runtime.close()
        }
    }

    @Test
    fun abandonedPreparedSubmissionReleasesCoreAdmissionLock() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            runtime.prepareSubmission()
            runtime.abortPreparedSubmission()
            val reply = runtime.submit("/status")
            assertEquals("COMPLETED", reply.state)
        } finally {
            runtime.close()
        }
    }

    @Test
    fun closingDuringPreparedSubmissionDefersStoreCloseUntilAdmissionUnlocks() {
        val runtime = DwCoreRuntime(context)
        runtime.prepareSubmission()
        runtime.close()
        runtime.abortPreparedSubmission()

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            database.rawQuery("PRAGMA quick_check", null).use { cursor ->
                assertTrue(cursor.moveToFirst())
                assertEquals("ok", cursor.getString(0).lowercase())
            }
        } finally {
            database.close()
        }
    }

    @Test
    fun summaryCommandWithoutSourceRequestsInputInsteadOfGeneratingPlaceholder() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val reply = runtime.submit("/summarize-and-actions")
            assertEquals("NEEDS_INPUT", reply.state)
            assertTrue(reply.assistantText.contains("Sertakan teks sumber"))
            assertEquals("NEEDS_INPUT", runtime.history().single().state)
        } finally {
            runtime.close()
        }
    }

    @Test
    fun emptyMemoryCommandsRequestInputInsteadOfFailingOrSearchingAllNotes() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val save = runtime.submit("/remember")
            assertEquals("NEEDS_INPUT", save.state)
            assertTrue(save.assistantText.contains("Sertakan catatan"))
            val search = runtime.submit("/recall")
            assertEquals("NEEDS_INPUT", search.state)
            assertTrue(search.assistantText.contains("Sertakan kata kunci"))
            assertEquals(2, runtime.history().size)
            assertEquals(0, runtime.diagnostics().knowledgeCount)
        } finally {
            runtime.close()
        }
    }

    @Test
    fun taskContentIsEncryptedAtRestAndDecryptedForCoreHistory() = runBlocking {
        val runtime = DwCoreRuntime(context)
        val reply = runtime.submit("/status")
        assertEquals("COMPLETED", reply.state)

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            database.rawQuery(
                "SELECT user_text,assistant_text FROM core_tasks WHERE task_id=?",
                arrayOf(reply.taskId)
            ).use { cursor ->
                assertEquals(true, cursor.moveToFirst())
                val storedUser = cursor.getString(0)
                val storedAssistant = cursor.getString(1)
                assertEquals(true, storedUser.startsWith("dwcore:v1:"))
                assertEquals(true, storedAssistant.startsWith("dwcore:v1:"))
                assertEquals(false, storedUser.contains("/status"))
                assertEquals(false, storedAssistant.contains(reply.assistantText))
            }
        } finally {
            database.close()
        }

        databaseCheckpointPayloadsAreEncrypted(reply.taskId)
        val snapshotDatabase = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            snapshotDatabase.rawQuery(
                "SELECT snapshot FROM core_brain_snapshots WHERE task_id=?",
                arrayOf(reply.taskId)
            ).use { cursor ->
                assertTrue(cursor.moveToFirst())
                val snapshot = cursor.getString(0)
                assertTrue(snapshot.startsWith("dwcore:v1:"))
                assertTrue(!snapshot.contains("status"))
                assertTrue(!snapshot.contains("output_verified"))
            }
        } finally {
            snapshotDatabase.close()
        }

        val restored = runtime.history().single()
        assertEquals("/status", restored.userText)
        assertEquals(reply.assistantText, restored.assistantText)
        runtime.close()
    }

    @Test
    fun tamperedBrainSnapshotIsCountedInvalidAndExcludedFromAcceptedTotals() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val reply = runtime.submit("/status")
            assertEquals("COMPLETED", reply.state)
            val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
            try {
                val values = ContentValues().apply { put("snapshot", "dwcore:v1:tampered") }
                assertEquals(1, database.update("core_brain_snapshots", values, "task_id=?", arrayOf(reply.taskId)))
            } finally {
                database.close()
            }
            val diagnostics = runtime.diagnostics()
            assertEquals(1, diagnostics.brainSnapshotCount)
            assertEquals(1, diagnostics.brainSnapshotInvalidCount)
            assertEquals(0, diagnostics.brainObjectiveCount)
            assertEquals(0, diagnostics.brainAcceptedObjectiveCount)
        } finally {
            runtime.close()
        }
    }

    @Test
    fun taskJournalStoresLifecycleMetadataAndEvidenceDigestOnly() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val reply = runtime.submit("/status")
            assertEquals("COMPLETED", reply.state)
            val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
            try {
                database.rawQuery(
                    "SELECT reason_code,evidence_sha256 FROM core_task_events WHERE task_id=? ORDER BY event_id",
                    arrayOf(reply.taskId)
                ).use { cursor ->
                    val reasons = mutableListOf<String>()
                    var evidenceCount = 0
                    while (cursor.moveToNext()) {
                        val reason = cursor.getString(0)
                        reasons += reason
                        assertTrue(!reason.contains("/status"))
                        if (!cursor.isNull(1)) {
                            evidenceCount += 1
                            assertTrue(cursor.getString(1).matches(Regex("[0-9a-f]{64}")))
                        }
                    }
                    assertEquals(
                        listOf(
                            "task_registered", "task_started", "brain_snapshot_saved",
                            "step_running", "brain_snapshot_saved", "step_completed",
                            "brain_snapshot_saved", "task_completed"
                        ),
                        reasons
                    )
                    assertEquals(1, evidenceCount)
                }
                val updateBlocked = runCatching {
                    database.execSQL("UPDATE core_task_events SET reason_code='tampered' WHERE task_id=?", arrayOf(reply.taskId))
                }.exceptionOrNull() is SQLiteException
                val deleteBlocked = runCatching {
                    database.execSQL("DELETE FROM core_task_events WHERE task_id=?", arrayOf(reply.taskId))
                }.exceptionOrNull() is SQLiteException
                assertTrue(updateBlocked)
                assertTrue(deleteBlocked)
            } finally {
                database.close()
            }
        } finally {
            runtime.close()
        }
    }

    @Test
    fun versionEightDatabaseUpgradeInstallsJournalAndBrainSnapshotSchema() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val reply = firstRuntime.submit("/status")
        firstRuntime.close()

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            database.execSQL("DROP TRIGGER IF EXISTS core_task_events_no_update")
            database.execSQL("DROP TRIGGER IF EXISTS core_task_events_no_delete")
            database.version = 8
        } finally {
            database.close()
        }

        val upgradedRuntime = DwCoreRuntime(context)
        try {
            val db = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
            try {
                assertEquals(12, db.version)
                db.rawQuery(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='core_learning_candidates'",
                    null
                ).use { cursor -> assertTrue(cursor.moveToFirst()) }
                db.rawQuery(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='core_brain_snapshots'",
                    null
                ).use { cursor -> assertTrue(cursor.moveToFirst()) }
                val knowledgeColumns = db.rawQuery("PRAGMA table_info(core_knowledge)", null).use { cursor ->
                    buildSet { while (cursor.moveToNext()) add(cursor.getString(1)) }
                }
                assertTrue(knowledgeColumns.containsAll(setOf(
                    "category", "tags_json", "provenance", "content_sha256", "expires_at",
                    "source_id", "source_version", "confidence", "owner_scope", "owner_consented", "metadata_enc"
                )))
                val blocked = runCatching {
                    db.execSQL("UPDATE core_task_events SET reason_code='tampered' WHERE task_id=?", arrayOf(reply.taskId))
                }.exceptionOrNull() is SQLiteException
                assertTrue(blocked)
            } finally {
                db.close()
            }
            val diagnostics = upgradedRuntime.diagnostics()
            assertEquals(8, diagnostics.eventCount)
            assertEquals(1, diagnostics.brainSnapshotCount)
            assertEquals(0, diagnostics.brainSnapshotInvalidCount)
        } finally {
            upgradedRuntime.close()
        }
    }

    @Test
    fun versionTenKnowledgeRowsMigrateToConsentMetadataAndRemainReadable() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val saved = firstRuntime.submit("/remember legacy technical memory v10 migration must preserve this note.")
        assertEquals("COMPLETED", saved.state)
        firstRuntime.close()

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            database.execSQL("ALTER TABLE core_knowledge RENAME TO core_knowledge_v11")
            database.execSQL(
                "CREATE TABLE core_knowledge (entry_id TEXT PRIMARY KEY NOT NULL, content TEXT NOT NULL, created_at INTEGER NOT NULL)"
            )
            database.execSQL(
                "INSERT INTO core_knowledge(entry_id,content,created_at) " +
                    "SELECT entry_id,content,created_at FROM core_knowledge_v11"
            )
            database.execSQL("DROP TABLE core_knowledge_v11")
            database.version = 10
        } finally {
            database.close()
        }

        val upgradedRuntime = DwCoreRuntime(context)
        try {
            val recall = upgradedRuntime.submit("/recall v10 migration")
            assertEquals("COMPLETED", recall.state)
            assertTrue(recall.assistantText.contains("v10 migration must preserve this note"))
            val db = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
            try {
                db.rawQuery(
                    "SELECT content,metadata_enc,content_sha256,owner_consented FROM core_knowledge",
                    null
                ).use { cursor ->
                    assertTrue(cursor.moveToFirst())
                    assertTrue(cursor.getString(0).startsWith("dwcore:v1:"))
                    assertTrue(cursor.getString(1).startsWith("dwcore:v1:"))
                    assertTrue(cursor.getString(2).matches(Regex("[0-9a-f]{64}")))
                    assertEquals(1, cursor.getInt(3))
                }
            } finally {
                db.close()
            }
        } finally {
            upgradedRuntime.close()
        }
    }

    @Test
    fun versionFourPlaintextRowsAreEncryptedDuringDatabaseUpgrade() = runBlocking {
        val now = System.currentTimeMillis()
        val legacy = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            legacy.execSQL(
                "CREATE TABLE core_tasks (" +
                    "task_id TEXT PRIMARY KEY NOT NULL,idempotency_key TEXT NOT NULL UNIQUE," +
                    "user_text TEXT NOT NULL,assistant_text TEXT NOT NULL DEFAULT ''," +
                    "risk TEXT NOT NULL,approval_required INTEGER NOT NULL,state TEXT NOT NULL," +
                    "attempts INTEGER NOT NULL,max_attempts INTEGER NOT NULL,last_error_kind TEXT," +
                    "evidence_ref TEXT,created_at INTEGER NOT NULL,updated_at INTEGER NOT NULL)"
            )
            legacy.execSQL(
                "CREATE TABLE core_checkpoints (" +
                    "task_id TEXT NOT NULL,step_id TEXT NOT NULL,step_index INTEGER NOT NULL," +
                    "state TEXT NOT NULL,input_sha256 TEXT NOT NULL,output_sha256 TEXT," +
                    "updated_at INTEGER NOT NULL,PRIMARY KEY(task_id,step_id))"
            )
            legacy.execSQL(
                "INSERT INTO core_tasks(task_id,idempotency_key,user_text,assistant_text,risk," +
                    "approval_required,state,attempts,max_attempts,created_at,updated_at) " +
                    "VALUES('legacy-1','legacy-1','pesan lama Owner','jawaban lama DW'," +
                    "'normal',0,'COMPLETED',1,2,?,?)",
                arrayOf(now, now)
            )
            legacy.version = 4
        } finally {
            legacy.close()
        }

        val runtime = DwCoreRuntime(context)
        val restored = runtime.history().single()
        assertEquals("legacy-1", restored.taskId)
        assertEquals("pesan lama Owner", restored.userText)
        assertEquals("jawaban lama DW", restored.assistantText)

        val upgraded = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            upgraded.rawQuery(
                "SELECT user_text,assistant_text FROM core_tasks WHERE task_id='legacy-1'",
                null
            ).use { cursor ->
                assertEquals(true, cursor.moveToFirst())
                assertEquals(true, cursor.getString(0).startsWith("dwcore:v1:"))
                assertEquals(true, cursor.getString(1).startsWith("dwcore:v1:"))
            }
        } finally {
            upgraded.close()
        }
        runtime.close()
    }

    @Test
    fun queuedTaskRequiresResubmissionAfterRestart() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val reply = firstRuntime.submit("/status")
        firstRuntime.close()

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            val values = ContentValues().apply { put("state", "QUEUED") }
            assertEquals(1, database.update("core_tasks", values, "task_id=?", arrayOf(reply.taskId)))
        } finally {
            database.close()
        }

        val restartedRuntime = DwCoreRuntime(context)
        val restored = restartedRuntime.history().single()
        assertEquals("NEEDS_INPUT", restored.state)
        assertEquals(9, restartedRuntime.diagnostics().eventCount)
        assertEquals(
            "Tugas tertunda sebelum eksekusi. Kirim ulang untuk memulai dengan sesi baru.",
            restored.assistantText
        )
        restartedRuntime.close()
    }

    @Test
    fun runningTaskIsMarkedInterruptedInsteadOfReplayed() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val reply = firstRuntime.submit("/status")
        firstRuntime.close()

        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            val values = ContentValues().apply { put("state", "RUNNING") }
            assertEquals(1, database.update("core_tasks", values, "task_id=?", arrayOf(reply.taskId)))
            assertEquals(1, database.update("core_checkpoints", values, "task_id=?", arrayOf(reply.taskId)))
        } finally {
            database.close()
        }

        val restartedRuntime = DwCoreRuntime(context)
        val restored = restartedRuntime.history().single()
        assertEquals("BLOCKED", restored.state)
        assertNotNull(restored.assistantText)
        assertEquals("Tugas dihentikan ketika aplikasi tidak aktif. Recovery evidence is incomplete.", restored.assistantText)
        assertEquals("BLOCKED", checkpointState(reply.taskId))
        assertEquals(10, restartedRuntime.diagnostics().eventCount)
        restartedRuntime.close()
    }

    private fun databaseCheckpointPayloadsAreEncrypted(taskId: String) {
        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        try {
            database.rawQuery(
                "SELECT step_id,input_payload,output_payload FROM core_checkpoints WHERE task_id=?",
                arrayOf(taskId)
            ).use { cursor ->
                assertEquals(true, cursor.moveToFirst())
                val stepId = cursor.getString(0)
                val input = cursor.getString(1)
                val output = cursor.getString(2)
                assertEquals(true, input.startsWith("dwcore:v1:"))
                assertEquals(true, output.startsWith("dwcore:v1:"))
                assertEquals(false, input.contains("/status"))
                assertEquals(false, output.contains("DW Core lokal aktif"))
                assertEquals("status", stepId)
            }
        } finally {
            database.close()
        }
    }

    private fun checkpointState(taskId: String): String? {
        val database = context.openOrCreateDatabase(DATABASE_NAME, Context.MODE_PRIVATE, null)
        return try {
            database.rawQuery(
                "SELECT state FROM core_checkpoints WHERE task_id=?",
                arrayOf(taskId)
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
        } finally {
            database.close()
        }
    }

    companion object {
        private const val DATABASE_NAME = "dw_core.db"
    }
}
