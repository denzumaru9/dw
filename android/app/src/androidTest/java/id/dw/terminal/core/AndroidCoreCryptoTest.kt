package id.dw.terminal.core

import androidx.test.core.app.ApplicationProvider
import android.content.Context
import id.dw.terminal.core.crypto.AndroidCoreCrypto
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import androidx.test.ext.junit.runners.AndroidJUnit4

@RunWith(AndroidJUnit4::class)
class AndroidCoreCryptoTest {
    private val context: Context
        get() = ApplicationProvider.getApplicationContext()

    @Test
    fun aesGcmRoundTripAndRandomizedCiphertext() {
        val crypto = AndroidCoreCrypto(context)
        val plainText = "Pesan Owner yang harus tetap privat."
        val first = crypto.encrypt(plainText, "test:message:v1")
        val second = crypto.encrypt(plainText, "test:message:v1")

        assertTrue(first.startsWith("dwcore:v1:"))
        assertNotEquals(plainText, first)
        assertNotEquals(first, second)
        assertEquals(plainText, crypto.decrypt(first, "test:message:v1"))
        val encryptedEmpty = crypto.encrypt("", "test:empty:v1")
        assertEquals("", crypto.decrypt(encryptedEmpty, "test:empty:v1"))
    }

    @Test
    fun authenticatedDataPreventsCrossColumnDecryption() {
        val crypto = AndroidCoreCrypto(context)
        val encrypted = crypto.encrypt("isi pesan", "core_tasks:task-1:user_text:v1")

        runCatching {
            crypto.decrypt(encrypted, "core_tasks:task-1:assistant_text:v1")
        }.onSuccess {
            error("Ciphertext was accepted with different authenticated data.")
        }
    }
    @Test
    fun brainSnapshotCiphertextIsBoundToItsTaskIdentity() {
        val crypto = AndroidCoreCrypto(context)
        val encrypted = crypto.encrypt("brain snapshot", "core_brain_snapshots:task-1:snapshot:v1")
        assertEquals("brain snapshot", crypto.decrypt(encrypted, "core_brain_snapshots:task-1:snapshot:v1"))
        runCatching {
            crypto.decrypt(encrypted, "core_brain_snapshots:task-2:snapshot:v1")
        }.onSuccess { error("Brain snapshot ciphertext was accepted for a different task.") }
    }

    @Test
    fun existingKeystoreKeyRepairsAnInterruptedCreationMarker() {
        val preferences = context.getSharedPreferences("dw_core_crypto_state", Context.MODE_PRIVATE)
        assertTrue(preferences.edit().putBoolean("content_key_created", false).commit())
        val crypto = AndroidCoreCrypto(context)
        crypto.encrypt("marker recovery", "test:marker:v1")
        assertTrue(preferences.getBoolean("content_key_created", false))
    }
}
