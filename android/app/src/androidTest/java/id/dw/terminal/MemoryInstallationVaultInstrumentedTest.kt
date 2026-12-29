package id.dw.terminal

import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import android.content.Context
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class MemoryInstallationVaultInstrumentedTest {
    @Test
    fun credentialIsEncryptedAtRestAndCanBeCleared() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        MemoryInstallationVault.clear(context)
        val credential = MemoryInstallationCredential(
            installationId = "dw-android-00000000-0000-4000-8000-000000000001",
            token = "abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"
        )
        MemoryInstallationVault.save(context, credential)
        val prefs = context.getSharedPreferences("dw_memory_installation_secure_v1", Context.MODE_PRIVATE)
        assertFalse(prefs.getString("installation_token", "").orEmpty().contains(credential.token))
        assertEquals(credential, MemoryInstallationVault.load(context))
        MemoryInstallationVault.clear(context)
        assertNull(MemoryInstallationVault.load(context))
    }

    @Test
    fun rejectsMalformedInstallationCredentialsBeforePersistence() {
        val context = ApplicationProvider.getApplicationContext<Context>()
        org.junit.Assert.assertThrows(IllegalArgumentException::class.java) {
            MemoryInstallationVault.save(
                context,
                MemoryInstallationCredential("bad/id", "x".repeat(43))
            )
        }
    }
}
