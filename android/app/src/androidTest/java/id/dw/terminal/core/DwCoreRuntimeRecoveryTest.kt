package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DwCoreRuntimeRecoveryTest {
    private lateinit var context: Context

    @Before
    fun setUp() {
        context = ApplicationProvider.getApplicationContext()
        context.deleteDatabase(DATABASE_NAME)
    }

    @After
    fun tearDown() {
        context.deleteDatabase(DATABASE_NAME)
    }

    @Test
    fun completedReplyPersistsAcrossRuntimeRestart() = runBlocking {
        val firstRuntime = DwCoreRuntime(context)
        val reply = firstRuntime.submit("/status")
        assertEquals("COMPLETED", reply.state)
        assertEquals(reply.assistantText, firstRuntime.history().single().assistantText)
        assertEquals("COMPLETED", checkpointState(reply.taskId))
        firstRuntime.close()

        val restartedRuntime = DwCoreRuntime(context)
        val restored = restartedRuntime.history().single()
        assertEquals(reply.taskId, restored.taskId)
        assertEquals(reply.assistantText, restored.assistantText)
        assertEquals("COMPLETED", restored.state)
        assertEquals("COMPLETED", checkpointState(reply.taskId))
        restartedRuntime.close()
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
        restartedRuntime.close()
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
