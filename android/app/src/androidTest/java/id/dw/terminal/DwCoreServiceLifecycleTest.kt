package id.dw.terminal

import android.content.Context
import android.content.Intent
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.rule.ServiceTestRule
import id.dw.terminal.core.DwCoreRuntime
import org.junit.After
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertNotSame
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class DwCoreServiceLifecycleTest {
    private val context = ApplicationProvider.getApplicationContext<Context>()
    private var boundService: DwCoreService? = null

    @get:Rule
    val serviceRule = ServiceTestRule()

    @After
    fun cleanup() {
        boundService?.closeRuntime()
        boundService = null
        TokenVault.clear(context)
        context.deleteDatabase("dw_core.db")
    }

    @Test
    fun serviceWaitsForOwnerAuthenticationAndCanReinitializeAfterLogout() {
        TokenVault.clear(context)
        context.deleteDatabase("dw_core.db")

        val binder = serviceRule.bindService(Intent(context, DwCoreService::class.java))
        val service = (binder as DwCoreService.LocalBinder).service()
        boundService = service

        assertNull(service.initializeIfAuthenticated())

        TokenVault.save(context, "owner-token-for-core-service-lifecycle-test-0123456789")
        val firstRuntime: DwCoreRuntime = service.initializeIfAuthenticated()
            ?: throw AssertionError("Core runtime did not initialize after Owner authentication.")
        assertNotNull(service.runtime)

        service.closeRuntime()
        assertNull(service.runtime)

        TokenVault.clear(context)
        assertNull(service.initializeIfAuthenticated())

        TokenVault.save(context, "owner-token-for-core-service-lifecycle-test-0123456789")
        val secondRuntime = service.initializeIfAuthenticated()
            ?: throw AssertionError("Core runtime did not reinitialize after a new Owner login.")
        assertNotSame(firstRuntime, secondRuntime)
        assertNotNull(service.runtime)
    }
}
