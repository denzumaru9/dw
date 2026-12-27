package id.dw.terminal

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class TerminalStorageInstrumentedTest {
    private val context: Context = ApplicationProvider.getApplicationContext()

    @Before
    fun clearTestStorage() {
        context.getSharedPreferences(OUTBOX_STORE, Context.MODE_PRIVATE).edit().clear().commit()
        context.getSharedPreferences(TOKEN_STORE, Context.MODE_PRIVATE).edit().clear().commit()
        context.getSharedPreferences(SYNC_STORE, Context.MODE_PRIVATE).edit().clear().commit()
    }

    @After
    fun cleanTestStorage() {
        context.getSharedPreferences(OUTBOX_STORE, Context.MODE_PRIVATE).edit().clear().commit()
        context.getSharedPreferences(TOKEN_STORE, Context.MODE_PRIVATE).edit().clear().commit()
        context.getSharedPreferences(SYNC_STORE, Context.MODE_PRIVATE).edit().clear().commit()
    }

    @Test
    fun encryptedOutboxSurvivesStoreRecreationWithoutPersistingPlaintext() {
        val secretText = "dw-outbox-instrumented-payload"
        val queued = TerminalOutbox(context).enqueue(secretText)

        val persisted = context.getSharedPreferences(OUTBOX_STORE, Context.MODE_PRIVATE)
            .getString(OUTBOX_KEY, null)

        assertTrue("Encrypted queue must be persisted", !persisted.isNullOrBlank())
        assertFalse("Plaintext message must not appear in preferences", persisted!!.contains(secretText))

        val restored = TerminalOutbox(context).pending()
        assertEquals(1, restored.size)
        assertEquals(queued.id, restored.single().id)
        assertEquals(secretText, restored.single().text)
        assertEquals(queued.createdAt, restored.single().createdAt)
    }

    @Test
    fun unreadableOutboxIsPreservedInsteadOfBeingOverwritten() {
        val corruptValue = "not-valid-base64!"
        context.getSharedPreferences(OUTBOX_STORE, Context.MODE_PRIVATE)
            .edit()
            .putString(OUTBOX_KEY, corruptValue)
            .commit()

        val error = assertThrows(IllegalStateException::class.java) {
            TerminalOutbox(context).pending()
        }

        assertTrue(error.message.orEmpty().contains("tidak dapat dibaca"))
        assertEquals(
            corruptValue,
            context.getSharedPreferences(OUTBOX_STORE, Context.MODE_PRIVATE)
                .getString(OUTBOX_KEY, null)
        )
    }

    @Test
    fun tokenVaultEncryptsPersistsReloadsAndClearsOwnerToken() {
        val token = "instrumented-owner-token-" + "x".repeat(48)
        TokenVault.save(context, token)

        val persisted = context.getSharedPreferences(TOKEN_STORE, Context.MODE_PRIVATE)
            .getString(TOKEN_KEY, null)

        assertTrue("Encrypted token must be persisted", !persisted.isNullOrBlank())
        assertFalse("Plaintext token must not appear in preferences", persisted!!.contains(token))
        assertEquals(token, TokenVault.load(context))

        TokenVault.clear(context)
        assertEquals(null, TokenVault.load(context))
        assertEquals(
            null,
            context.getSharedPreferences(TOKEN_STORE, Context.MODE_PRIVATE)
                .getString(TOKEN_KEY, null)
        )
    }


    @Test
    fun inboxCursorIsPersistentAndNeverMovesBackward() {
        val first = TerminalInboxCursor(context)
        assertEquals(0L, first.current())
        assertTrue(first.advance(42L))
        assertEquals(42L, TerminalInboxCursor(context).current())
        assertTrue(TerminalInboxCursor(context).advance(17L))
        assertEquals(42L, first.current())
    }


    @Test
    fun inboxBaselineSkipsHistoricalRepliesAndAllowsNewReplies() {
        val cursor = TerminalInboxCursor(context)
        val baseline = 1_609_459_200_000L // 2021-01-01T00:00:00Z

        assertTrue(cursor.initializeBaseline(12L, baseline))
        assertFalse(cursor.isNewSinceBaseline("1609459199")) // Gateway Unix seconds
        assertTrue(cursor.isNewSinceBaseline("1609459200"))
        assertTrue(cursor.isNewSinceBaseline("2021-01-01T00:00:00Z"))
        assertFalse(cursor.isNewSinceBaseline("not-a-timestamp"))
        assertTrue(cursor.initializeBaseline(99L, baseline + 10_000L))
        assertEquals(99L, cursor.current())
        assertTrue(cursor.isNewSinceBaseline("2021-01-01T00:00:05Z"))
    }

    private companion object {
        const val OUTBOX_STORE = "dw_terminal_outbox_v1"
        const val OUTBOX_KEY = "encrypted_pending_messages"
        const val TOKEN_STORE = "dw_terminal_secure"
        const val TOKEN_KEY = "owner_token"
        const val SYNC_STORE = "dw_terminal_inbox_sync_v1"
    }
}
