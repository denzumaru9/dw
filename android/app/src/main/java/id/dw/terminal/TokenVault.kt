package id.dw.terminal

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal object TokenVault {
    private const val STORE = "dw_terminal_secure"
    private const val KEY_ALIAS = "dw_terminal_owner_token_v1"
    private const val TOKEN_KEY = "owner_token"
    private const val AUTHENTICATED_AT_KEY = "owner_authenticated_at"
    private const val OFFLINE_SESSION_MAX_AGE_MS = 30L * 24 * 60 * 60 * 1000

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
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
        return generator.generateKey()
    }

    fun save(context: Context, token: String) {
        require(token.toByteArray(Charsets.UTF_8).size >= 32) { "Token must contain at least 32 bytes." }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val encrypted = cipher.doFinal(token.toByteArray(Charsets.UTF_8))
        val packed = cipher.iv + encrypted
        check(
            context.getSharedPreferences(STORE, Context.MODE_PRIVATE)
                .edit()
                .putString(TOKEN_KEY, Base64.encodeToString(packed, Base64.NO_WRAP))
                .putLong(AUTHENTICATED_AT_KEY, System.currentTimeMillis())
                .commit()
        ) { "Owner token could not be persisted securely." }
    }

    fun load(context: Context): String? {
        val preferences = context.getSharedPreferences(STORE, Context.MODE_PRIVATE)
        val packedText = preferences.getString(TOKEN_KEY, null) ?: return null
        val authenticatedAt = preferences.getLong(AUTHENTICATED_AT_KEY, 0L)
        val age = System.currentTimeMillis() - authenticatedAt
        if (authenticatedAt <= 0L || age < 0L || age > OFFLINE_SESSION_MAX_AGE_MS) return null
        return try {
            val packed = Base64.decode(packedText, Base64.NO_WRAP)
            require(packed.size > 12)
            val iv = packed.copyOfRange(0, 12)
            val encrypted = packed.copyOfRange(12, packed.size)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, iv))
            String(cipher.doFinal(encrypted), Charsets.UTF_8)
        } catch (_: Exception) {
            null
        }
    }

    fun clear(context: Context) {
        check(
            context.getSharedPreferences(STORE, Context.MODE_PRIVATE)
                .edit()
                .remove(TOKEN_KEY)
                .remove(AUTHENTICATED_AT_KEY)
                .commit()
        ) { "Owner token could not be cleared from local storage." }
    }
}
