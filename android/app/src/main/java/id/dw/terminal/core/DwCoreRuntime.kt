package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import java.util.UUID

data class CoreReply(val taskId: String, val userText: String, val assistantText: String, val state: String)

/** Offline deterministic Core foundation. This is not an LLM or a substitute for local inference. */
class DwCoreRuntime(context: Context) {
    private val store = CoreStore(context.applicationContext)

    fun submit(text: String): CoreReply {
        val normalized = text.trim()
        require(normalized.isNotEmpty()) { "Pesan tidak boleh kosong." }
        require(normalized.length <= MAX_INPUT_CHARS) { "Pesan terlalu panjang." }
        val id = UUID.randomUUID().toString()
        val reply = when (normalized.lowercase()) {
            "/status" -> "DW Core lokal aktif. Penyimpanan tugas tersedia. Model AI lokal belum terpasang atau belum lulus uji perangkat."
            "/help" -> "Perintah lokal: /status dan /help. Percakapan AI penuh memerlukan integrasi model lokal yang belum tersedia."
            else -> "Pesan tersimpan secara lokal. Namun model AI lokal belum tersedia, jadi DW belum dapat menalar isi pesan ini secara offline. Gunakan /status untuk melihat kesiapan Core."
        }
        store.persist(id, normalized, reply)
        return CoreReply(id, normalized, reply, "COMPLETED")
    }

    fun history(): List<CoreReply> = store.history()

    companion object { private const val MAX_INPUT_CHARS = 4000 }
}

private class CoreStore(context: Context) : SQLiteOpenHelper(context, "dw_core.db", null, 1) {
    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE core_tasks (task_id TEXT PRIMARY KEY NOT NULL, user_text TEXT NOT NULL, assistant_text TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('COMPLETED')), created_at INTEGER NOT NULL)")
        db.execSQL("CREATE INDEX idx_core_tasks_created ON core_tasks(created_at)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        throw IllegalStateException("Migrasi DW Core harus didefinisikan eksplisit.")
    }

    fun persist(id: String, input: String, output: String) {
        val values = ContentValues().apply {
            put("task_id", id); put("user_text", input); put("assistant_text", output)
            put("state", "COMPLETED"); put("created_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            check(db.insertOrThrow("core_tasks", null, values) != -1L)
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
    }

    fun history(): List<CoreReply> {
        val result = mutableListOf<CoreReply>()
        readableDatabase.query("core_tasks", arrayOf("task_id", "user_text", "assistant_text", "state"),
            null, null, null, null, "created_at ASC", "200").use { cursor ->
            while (cursor.moveToNext()) result += CoreReply(
                cursor.getString(0), cursor.getString(1), cursor.getString(2), cursor.getString(3)
            )
        }
        return result
    }
}
