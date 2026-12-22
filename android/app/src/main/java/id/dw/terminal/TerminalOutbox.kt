package id.dw.terminal

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import org.json.JSONArray
import org.json.JSONObject
import java.security.KeyStore
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

internal data class PendingTerminalMessage(
    val id: String,
    val text: String,
    val createdAt: Long
)

/**
 * Small encrypted, durable outbox. Stable IDs make retry safe against a lost
 * HTTP response because the gateway deduplicates by client message ID.
 */
internal class TerminalOutbox(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences(
        "dw_terminal_outbox_v1",
        Context.MODE_PRIVATE
    )

    private fun key(): SecretKey {
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (store.getKey(KEY_ALIAS, null) as? SecretKey)?.let { return it }
        val generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        generator.init(
            KeyGenParameterSpec.Builder(
                KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
            )
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build()
        )
        return generator.generateKey()
    }

    private fun read(): MutableList<PendingTerminalMessage> {
        val packedValue = preferences.getString(OUTBOX_KEY, null) ?: return mutableListOf()
        return try {
            val packed = Base64.decode(packedValue, Base64.NO_WRAP)
            require(packed.size > IV_BYTES)
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(
                Cipher.DECRYPT_MODE,
                key(),
                GCMParameterSpec(TAG_BITS, packed.copyOfRange(0, IV_BYTES))
            )
            val plain = cipher.doFinal(packed.copyOfRange(IV_BYTES, packed.size))
            val array = JSONArray(String(plain, Charsets.UTF_8))
            require(array.length() <= MAX_ITEMS)
            MutableList(array.length()) { index ->
                val item = array.getJSONObject(index)
                val id = item.getString("id")
                require(runCatching { UUID.fromString(id) }.isSuccess)
                val text = item.getString("text")
                require(text.isNotBlank() && text.length <= MAX_MESSAGE_CHARS)
                PendingTerminalMessage(id, text, item.getLong("created_at"))
            }
        } catch (error: Exception) {
            throw IllegalStateException(
                "Antrean offline terenkripsi tidak dapat dibaca; data dipertahankan dan tidak ditimpa.",
                error
            )
        }
    }

    private fun write(items: List<PendingTerminalMessage>) {
        require(items.size <= MAX_ITEMS)
        val array = JSONArray()
        items.forEach { item ->
            array.put(
                JSONObject()
                    .put("id", item.id)
                    .put("text", item.text)
                    .put("created_at", item.createdAt)
            )
        }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key())
        val packed = cipher.iv + cipher.doFinal(array.toString().toByteArray(Charsets.UTF_8))
        val saved = preferences.edit()
            .putString(OUTBOX_KEY, Base64.encodeToString(packed, Base64.NO_WRAP))
            .commit()
        check(saved) { "Antrean offline gagal disimpan secara persisten." }
    }

    fun enqueue(text: String): PendingTerminalMessage = synchronized(LOCK) {
        require(text.isNotBlank() && text.length <= MAX_MESSAGE_CHARS)
        val items = read()
        require(items.size < MAX_ITEMS) { "Antrean offline penuh; kirim pesan tertunda sebelum menambah pesan." }
        val item = PendingTerminalMessage(UUID.randomUUID().toString(), text, System.currentTimeMillis())
        items.add(item)
        write(items)
        item
    }

    fun pending(): List<PendingTerminalMessage> = synchronized(LOCK) { read().toList() }

    fun remove(id: String) = synchronized(LOCK) {
        val items = read()
        if (items.removeAll { it.id == id }) write(items)
    }

    fun clear() = synchronized(LOCK) {
        check(preferences.edit().remove(OUTBOX_KEY).commit()) {
            "Antrean offline gagal dibersihkan."
        }
    }

    private companion object {
        val LOCK = Any()
        const val KEY_ALIAS = "dw_terminal_outbox_aes_v1"
        const val OUTBOX_KEY = "encrypted_pending_messages"
        const val IV_BYTES = 12
        const val TAG_BITS = 128
        const val MAX_ITEMS = 100
        const val MAX_MESSAGE_CHARS = 4000
    }
}
