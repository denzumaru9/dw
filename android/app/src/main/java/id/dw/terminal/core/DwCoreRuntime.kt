package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import id.dw.terminal.core.execution.BoundedExecutor
import id.dw.terminal.core.planning.PlannedIntent
import id.dw.terminal.core.planning.TaskPlanner
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import java.util.UUID

data class CoreReply(
    val taskId: String,
    val userText: String,
    val assistantText: String,
    val state: String
)

/**
 * Phone-first deterministic Core composition root.
 * Natural-language requests are never answered with fabricated deterministic text:
 * they remain NEEDS_MODEL until a real local inference adapter is available.
 */
class DwCoreRuntime(context: Context) {
    private val store = CoreStore(context.applicationContext)
    private val planner = TaskPlanner()
    private val executor = BoundedExecutor(
        PolicyGate(CapabilityRegistry.phoneCoreDefaults())
    ).apply {
        bind("core.status", "read") {
            "DW Core lokal aktif. Penyimpanan lokal tersedia. Model AI lokal belum terintegrasi atau belum lulus uji perangkat."
        }
        bind("core.help", "read") {
            "Perintah lokal: /status dan /help. Permintaan bahasa alami memerlukan model lokal yang belum tersedia."
        }
    }

    fun submit(text: String): CoreReply {
        val normalized = text.trim()
        require(normalized.isNotEmpty()) { "Pesan tidak boleh kosong." }
        require(normalized.length <= MAX_INPUT_CHARS) { "Pesan terlalu panjang." }
        val id = UUID.randomUUID().toString()
        val plan = planner.plan(normalized)
        val result = when (plan.intent) {
            PlannedIntent.STATUS, PlannedIntent.HELP -> executor.execute(
                taskId = id,
                capability = requireNotNull(plan.capability),
                operation = requireNotNull(plan.operation),
                input = normalized,
                risk = plan.risk,
                offline = true
            )
            PlannedIntent.MODEL_REQUIRED -> null
            PlannedIntent.UNSUPPORTED -> null
        }
        val state: String
        val reply: String
        if (result != null && result.completed) {
            state = "COMPLETED"
            reply = result.output.orEmpty()
        } else if (plan.requiresInference) {
            state = "NEEDS_MODEL"
            reply = "Pesan disimpan secara lokal. DW belum dapat menalar permintaan ini karena model AI lokal belum terintegrasi."
        } else {
            state = "BLOCKED"
            reply = result?.reason ?: "Permintaan tidak didukung oleh Core lokal."
        }
        store.persist(id, normalized, reply, state)
        return CoreReply(id, normalized, reply, state)
    }

    fun history(): List<CoreReply> = store.history()

    companion object { private const val MAX_INPUT_CHARS = 4000 }
}

private class CoreStore(context: Context) : SQLiteOpenHelper(context, "dw_core.db", null, DATABASE_VERSION) {
    override fun onCreate(db: SQLiteDatabase) {
        createSchema(db)
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        db.beginTransaction()
        try {
            if (oldVersion < 2) {
                db.execSQL("ALTER TABLE core_tasks RENAME TO core_tasks_v1")
                createSchema(db)
                db.execSQL(
                    "INSERT INTO core_tasks(task_id,user_text,assistant_text,state,created_at) " +
                        "SELECT task_id,user_text,assistant_text,'COMPLETED',created_at FROM core_tasks_v1"
                )
                db.execSQL("DROP TABLE core_tasks_v1")
            }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    private fun createSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE core_tasks (" +
                "task_id TEXT PRIMARY KEY NOT NULL," +
                "user_text TEXT NOT NULL," +
                "assistant_text TEXT NOT NULL," +
                "state TEXT NOT NULL CHECK(state IN ('COMPLETED','NEEDS_MODEL','BLOCKED'))," +
                "created_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX idx_core_tasks_created ON core_tasks(created_at)")
    }

    fun persist(id: String, input: String, output: String, state: String) {
        require(state in setOf("COMPLETED", "NEEDS_MODEL", "BLOCKED"))
        val values = ContentValues().apply {
            put("task_id", id)
            put("user_text", input)
            put("assistant_text", output)
            put("state", state)
            put("created_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            check(db.insertOrThrow("core_tasks", null, values) != -1L)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun history(): List<CoreReply> {
        val result = mutableListOf<CoreReply>()
        readableDatabase.query(
            "core_tasks",
            arrayOf("task_id", "user_text", "assistant_text", "state"),
            null, null, null, null, "created_at ASC", "200"
        ).use { cursor ->
            while (cursor.moveToNext()) {
                result += CoreReply(
                    cursor.getString(0), cursor.getString(1), cursor.getString(2), cursor.getString(3)
                )
            }
        }
        return result
    }

    companion object { private const val DATABASE_VERSION = 2 }
}
