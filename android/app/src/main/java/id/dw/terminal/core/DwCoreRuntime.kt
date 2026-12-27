package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.contracts.TaskState
import id.dw.terminal.core.contracts.TaskTransitions
import id.dw.terminal.core.execution.BoundedExecutor
import id.dw.terminal.core.planning.PlannedIntent
import id.dw.terminal.core.planning.TaskPlanner
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import id.dw.terminal.core.validation.EvidenceVerifier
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
 * they remain NEEDS_INPUT until a real local inference adapter is available.
 */
class DwCoreRuntime(context: Context) {
    private val store = CoreStore(context.applicationContext)
    private val planner = TaskPlanner()
    private val evidenceVerifier = EvidenceVerifier()
    init { store.markInterruptedTasks() }
    private val executor = BoundedExecutor(
        PolicyGate(CapabilityRegistry.phoneCoreDefaults())
    ).apply {
        bind("core.status", "read") {
            "DW Core lokal aktif. Task ledger tersedia. Model AI lokal belum terintegrasi atau belum lulus uji perangkat."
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
        store.register(id, normalized)
        val plan = planner.plan(normalized)
        if (!plan.requiresInference) store.start(id)

        val result = when (plan.intent) {
            PlannedIntent.STATUS, PlannedIntent.HELP -> executor.execute(
                taskId = id,
                capability = requireNotNull(plan.capability),
                operation = requireNotNull(plan.operation),
                input = normalized,
                risk = plan.risk,
                offline = true
            )
            PlannedIntent.MODEL_REQUIRED, PlannedIntent.UNSUPPORTED -> null
        }

        val state: String
        val reply: String
        if (result != null && result.completed) {
            state = "COMPLETED"
            reply = result.output.orEmpty()
            val evidence = evidenceVerifier.create(
                id,
                requireNotNull(plan.capability),
                requireNotNull(plan.operation),
                reply
            )
            check(evidenceVerifier.verify(evidence, id)) { "Evidence verification failed." }
            store.complete(id, "sha256:" + evidence.sha256)
        } else if (plan.requiresInference) {
            state = "NEEDS_INPUT"
            reply = "Pesan tersimpan secara lokal. DW belum dapat menalar permintaan ini karena model AI lokal belum tersedia."
            store.needsInput(id, "local_model_unavailable")
        } else {
            state = "BLOCKED"
            reply = result?.reason ?: "Permintaan tidak didukung oleh Core lokal."
            store.block(id, "capability_unavailable")
        }
        return CoreReply(id, normalized, reply, state)
    }

    fun history(): List<CoreReply> = store.history()

    companion object { private const val MAX_INPUT_CHARS = 4000 }
}

/**
 * SQLite task ledger with idempotency and compare-and-set lifecycle transitions.
 * User-content encryption remains a separate required integration before production release.
 */
private class CoreStore(context: Context) : SQLiteOpenHelper(context, "dw_core.db", null, DATABASE_VERSION) {
    override fun onCreate(db: SQLiteDatabase) = createSchema(db)

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        db.beginTransaction()
        try {
            if (oldVersion < 3) {
                db.execSQL("ALTER TABLE core_tasks RENAME TO core_tasks_legacy")
                createSchema(db)
                db.execSQL(
                    "INSERT INTO core_tasks(task_id,idempotency_key,user_text,assistant_text,risk," +
                        "approval_required,state,attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at) " +
                        "SELECT task_id,task_id,user_text,assistant_text,'normal',0," +
                        "CASE WHEN state='NEEDS_MODEL' THEN 'NEEDS_INPUT' ELSE state END," +
                        "0,2,NULL,NULL,created_at,created_at FROM core_tasks_legacy"
                )
                db.execSQL("DROP TABLE core_tasks_legacy")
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
                "idempotency_key TEXT NOT NULL UNIQUE," +
                "user_text TEXT NOT NULL," +
                "assistant_text TEXT NOT NULL DEFAULT ''," +
                "risk TEXT NOT NULL CHECK(risk IN ('low','normal','high','critical'))," +
                "approval_required INTEGER NOT NULL CHECK(approval_required IN (0,1))," +
                "state TEXT NOT NULL CHECK(state IN ('QUEUED','NEEDS_INPUT','RUNNING','FAILED','BLOCKED','COMPLETED','CANCELLED'))," +
                "attempts INTEGER NOT NULL CHECK(attempts BETWEEN 0 AND 3)," +
                "max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 3)," +
                "last_error_kind TEXT," +
                "evidence_ref TEXT," +
                "created_at INTEGER NOT NULL," +
                "updated_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX idx_core_tasks_state_updated ON core_tasks(state,updated_at)")
    }

    fun register(id: String, input: String) {
        val now = System.currentTimeMillis()
        val values = ContentValues().apply {
            put("task_id", id)
            put("idempotency_key", id)
            put("user_text", input)
            put("assistant_text", "")
            put("risk", TaskRisk.NORMAL.wireValue)
            put("approval_required", 0)
            put("state", "QUEUED")
            put("attempts", 0)
            put("max_attempts", 2)
            put("created_at", now)
            put("updated_at", now)
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            val existing = db.query(
                "core_tasks", arrayOf("task_id"), "idempotency_key=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            if (existing == null) db.insertOrThrow("core_tasks", null, values)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun start(id: String) = transition(id, setOf("QUEUED"), "RUNNING", null, incrementAttempt = true)
    fun complete(id: String, evidence: String) =
        transition(id, setOf("RUNNING"), "COMPLETED", evidence, incrementAttempt = false)
    fun needsInput(id: String, error: String) =
        transition(id, setOf("QUEUED"), "NEEDS_INPUT", error, incrementAttempt = false)
    fun block(id: String, error: String) =
        transition(id, setOf("RUNNING"), "BLOCKED", error, incrementAttempt = false)

    private fun transition(
        id: String,
        expected: Set<String>,
        next: String,
        evidenceOrError: String?,
        incrementAttempt: Boolean
    ) {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val currentState = db.query(
                "core_tasks", arrayOf("state"), "task_id=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            check(currentState in expected) { "Illegal or missing task lifecycle transition." }
            val from = TaskState.valueOf(requireNotNull(currentState))
            val to = TaskState.valueOf(next)
            TaskTransitions.requireAllowed(from, to)
            val assignments = if (incrementAttempt) {
                "state=?,attempts=attempts+1,updated_at=?"
            } else if (next == "COMPLETED") {
                "state=?,evidence_ref=?,updated_at=?"
            } else {
                "state=?,last_error_kind=?,updated_at=?"
            }
            val args = mutableListOf<Any>(next)
            if (!incrementAttempt) args += (evidenceOrError ?: "")
            args += System.currentTimeMillis()
            args += id
            args.addAll(expected)
            val placeholders = expected.joinToString(",") { "?" }
            db.execSQL(
                "UPDATE core_tasks SET $assignments WHERE task_id=? AND state IN ($placeholders)",
                args.toTypedArray()
            )
            // Read back the row so a failed compare-and-set cannot be mistaken for success.
            val state = db.query(
                "core_tasks", arrayOf("state"), "task_id=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            check(state == next) { "Illegal or missing task lifecycle transition." }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun markInterruptedTasks() {
        val values = ContentValues().apply {
            put("state", "FAILED")
            put("last_error_kind", "worker_interrupted")
            put("updated_at", System.currentTimeMillis())
        }
        writableDatabase.update("core_tasks", values, "state=?", arrayOf("RUNNING"))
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

    companion object { private const val DATABASE_VERSION = 3 }
}
