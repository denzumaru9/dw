package id.dw.terminal.core.crypto

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/**
 * Authenticated encryption for Android Core content.
 *
 * The AES-256 key is non-exportable and held by Android Keystore. Ciphertext is
 * versioned and bound to its table/column through GCM additional authenticated data.
 * Decryption never creates or replaces a missing key.
 */
internal class AndroidCoreCrypto(context: Context) {
    private val appContext = context.applicationContext

    fun encrypt(plainText: String, aad: String): String {
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, getOrCreateKey())
        cipher.updateAAD(aad.toByteArray(Charsets.UTF_8))
        val encrypted = cipher.doFinal(plainText.toByteArray(Charsets.UTF_8))
        val packed = cipher.iv + encrypted
        return VERSION_PREFIX + Base64.encodeToString(packed, Base64.NO_WRAP)
    }

    fun decrypt(encoded: String, aad: String): String {
        require(encoded.startsWith(VERSION_PREFIX)) { "Core content is not in a supported encrypted format." }
        val packed = Base64.decode(encoded.removePrefix(VERSION_PREFIX), Base64.NO_WRAP)
        require(packed.size >= GCM_IV_BYTES + GCM_TAG_BYTES) { "Encrypted Core content is truncated." }
        val iv = packed.copyOfRange(0, GCM_IV_BYTES)
        val encrypted = packed.copyOfRange(GCM_IV_BYTES, packed.size)
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.DECRYPT_MODE, getExistingKey(), GCMParameterSpec(GCM_TAG_BITS, iv))
        cipher.updateAAD(aad.toByteArray(Charsets.UTF_8))
        return String(cipher.doFinal(encrypted), Charsets.UTF_8)
    }

    private fun getOrCreateKey(): SecretKey = synchronized(KEY_LOCK) {
        val store = loadKeyStore()
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { existing ->
            // A crash may occur after KeyStore creates the key but before its marker is
            // committed. No ciphertext can have been returned from encrypt() yet, so
            // safely seal that existing key's presence before using it.
            if (!preferences().getBoolean(KEY_CREATED_MARKER, false)) {
                check(preferences().edit().putBoolean(KEY_CREATED_MARKER, true).commit()) {
                    "DW Core encryption-key state could not be persisted."
                }
            }
            return@synchronized existing
        }

        check(!preferences().getBoolean(KEY_CREATED_MARKER, false)) {
            "DW Core encryption key is missing. Existing encrypted memory is locked; refusing to replace its key."
        }

        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, ANDROID_KEYSTORE)
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        val generated = generator.generateKey()
        if (!preferences().edit().putBoolean(KEY_CREATED_MARKER, true).commit()) {
            loadKeyStore().deleteEntry(KEY_ALIAS)
            throw IllegalStateException("DW Core encryption-key state could not be persisted.")
        }
        generated
    }

    /** Read-only check: never creates or rotates the encryption key. */
    fun isKeyAvailable(): Boolean = runCatching { getExistingKey(); true }.getOrDefault(false)

    private fun getExistingKey(): SecretKey {
        return (loadKeyStore().getKey(KEY_ALIAS, null) as? SecretKey)
            ?: throw IllegalStateException(
                "DW Core encryption key is unavailable. Memory remains locked; no replacement key was created."
            )
    }

    private fun loadKeyStore(): KeyStore =
        KeyStore.getInstance(ANDROID_KEYSTORE).apply { load(null) }

    private fun preferences() =
        appContext.getSharedPreferences(PREFERENCES, Context.MODE_PRIVATE)

    private companion object {
        const val ANDROID_KEYSTORE = "AndroidKeyStore"
        const val KEY_ALIAS = "dw_core_content_aes256_v1"
        const val PREFERENCES = "dw_core_crypto_state"
        const val KEY_CREATED_MARKER = "content_key_created"
        const val TRANSFORMATION = "AES/GCM/NoPadding"
        const val VERSION_PREFIX = "dwcore:v1:"
        const val GCM_IV_BYTES = 12
        const val GCM_TAG_BITS = 128
        const val GCM_TAG_BYTES = GCM_TAG_BITS / 8
        val KEY_LOCK = Any()
    }
}
