package id.dw.terminal

import android.content.Context
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.After
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class OfflineOwnerSessionTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private val session = OfflineOwnerSession(context)

    @After
    fun cleanup() {
        TokenVault.clear(context)
    }

    @Test
    fun recentlyVerifiedKeystoreSealedOwnerTokenUnlocksOfflineCore() {
        TokenVault.save(context, "owner-token-for-instrumentation-test-0123456789")
        assertTrue(session.isAuthenticated())
    }

    @Test
    fun expiredOfflineOwnerSessionFailsClosed() {
        TokenVault.save(context, "owner-token-for-instrumentation-test-0123456789")
        context.getSharedPreferences("dw_terminal_secure", Context.MODE_PRIVATE)
            .edit()
            .putLong("owner_authenticated_at", System.currentTimeMillis() - 31L * 24 * 60 * 60 * 1000)
            .commit()
        assertFalse(session.isAuthenticated())
    }

    @Test
    fun legacyTokenWithoutOfflineAuthenticationTimestampFailsClosed() {
        TokenVault.save(context, "owner-token-for-instrumentation-test-0123456789")
        context.getSharedPreferences("dw_terminal_secure", Context.MODE_PRIVATE)
            .edit()
            .remove("owner_authenticated_at")
            .commit()
        assertFalse(session.isAuthenticated())
    }
    @Test
    fun futureOfflineAuthenticationTimestampFailsClosed() {
        TokenVault.save(context, "owner-token-for-instrumentation-test-0123456789")
        context.getSharedPreferences("dw_terminal_secure", Context.MODE_PRIVATE)
            .edit()
            .putLong("owner_authenticated_at", System.currentTimeMillis() + 60_000L)
            .commit()
        assertFalse(session.isAuthenticated())
    }
}
