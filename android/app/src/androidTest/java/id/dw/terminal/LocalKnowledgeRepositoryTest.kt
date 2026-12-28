package id.dw.terminal

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import id.dw.terminal.core.DwCoreRuntime
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class LocalKnowledgeRepositoryTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()

    @Before
    fun prepareOwnerSessionAndCleanDatabase() {
        TokenVault.clear(context)
        context.deleteDatabase("dw_core.db")
        TokenVault.save(context, "owner-token-for-knowledge-test-0123456789")
    }

    @After
    fun cleanup() {
        TokenVault.clear(context)
        context.deleteDatabase("dw_core.db")
    }

    @Test
    fun rememberAndRecallPersistEncryptedKnowledgeOffline() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val saved = runtime.submit("/remember Catatan proyek: tenggat rilis adalah hari Jumat.")
            assertEquals("COMPLETED", saved.state)
            assertTrue(saved.assistantText.contains("tersimpan"))

            val database = context.openOrCreateDatabase("dw_core.db", Context.MODE_PRIVATE, null)
            try {
                database.rawQuery("SELECT content FROM core_knowledge", null).use { cursor ->
                    assertTrue(cursor.moveToFirst())
                    val stored = cursor.getString(0)
                    assertTrue(stored.startsWith("dwcore:v1:"))
                    assertTrue(!stored.contains("hari Jumat"))
                }
            } finally {
                database.close()
            }

            val recalled = runtime.submit("/recall tenggat rilis")
            assertEquals("COMPLETED", recalled.state)
            assertTrue(recalled.assistantText.contains("hari Jumat"))
        } finally {
            runtime.close()
        }
    }

    @Test
    fun recallOutputRemainsInsideBoundedExecutorLimit() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            repeat(5) { index ->
                val saved = runtime.submit("/remember marker-$index ${"x".repeat(3300)}")
                assertEquals("COMPLETED", saved.state)
            }
            val recalled = runtime.submit("/recall marker")
            assertEquals("COMPLETED", recalled.state)
            assertTrue(recalled.assistantText.length <= 11000)
            assertTrue(recalled.assistantText.contains("Catatan dipotong"))
        } finally {
            runtime.close()
        }
    }

    @Test
    fun knowledgeRepositoryCapsEntryCountAndRecallResults() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            repeat(101) { index ->
                val saved = runtime.submit("/remember marker-$index")
                assertEquals("COMPLETED", saved.state)
            }
            val database = context.openOrCreateDatabase("dw_core.db", Context.MODE_PRIVATE, null)
            try {
                database.rawQuery("SELECT COUNT(*) FROM core_knowledge", null).use { cursor ->
                    assertTrue(cursor.moveToFirst())
                    assertEquals(100, cursor.getInt(0))
                }
            } finally {
                database.close()
            }
            val recalled = runtime.submit("/recall marker-")
            assertEquals("COMPLETED", recalled.state)
            assertEquals(5, Regex("marker-").findAll(recalled.assistantText).count())
        } finally {
            runtime.close()
        }
    }

    @Test
    fun emptyKnowledgeCommandsRequestInputWithoutModelOrNetwork() = runBlocking {
        val runtime = DwCoreRuntime(context)
        try {
            val save = runtime.submit("/remember")
            assertEquals("NEEDS_INPUT", save.state)
            assertTrue(save.assistantText.contains("Sertakan catatan"))
            val search = runtime.submit("/recall")
            assertEquals("NEEDS_INPUT", search.state)
            assertTrue(search.assistantText.contains("Sertakan kata kunci"))
        } finally {
            runtime.close()
        }
    }
}
