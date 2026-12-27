package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.contracts.TaskState
import id.dw.terminal.core.contracts.TaskTransitions
import id.dw.terminal.core.execution.BoundedExecutor
import id.dw.terminal.core.inference.LlamaCppInferenceProvider
import id.dw.terminal.core.inference.LocalModelInfo
import id.dw.terminal.core.planning.PlannedIntent
import id.dw.terminal.core.planning.TaskPlanner
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import id.dw.terminal.core.validation.EvidenceVerifier
import java.util.UUID
import kotlinx.coroutines.CancellationException

data class CoreReply(
    val taskId: String,
    val userText: String,
    val assistantText: String,
    val state: String
)

/** Phone-first Core host. Cloud inference is never used as an automatic fallback. */
class DwCoreRuntime(context: Context) : AutoCloseable {
    private val store = CoreStore(context.applicationContext)
    private val planner = TaskPlanner()
    private val evidenceVerifier = EvidenceVerifier()
    private val policyGate = PolicyGate(CapabilityRegistry.phoneCoreDefaults())
    private val inferenceProvider = LlamaCppInferenceProvider(context.applicationContext.filesDir)
    private val executor = BoundedExecutor(policyGate).apply {
        bind("core.status", "read") {
            "DW Core lokal aktif. Task ledger tersedia. " +
                "Local model: ${if (inferenceProvider.isAvailable) "loaded" else "not loaded"}."
        }
        bind("core.help", "read") {
            "Perintah lokal: /status dan /help. Tugas bahasa alami memerlukan model GGUF lokal yang dimuat."
        }
    }

    init { store.markInterruptedTasks() }

    val isModelLoaded: Boolean get() = inferenceProvider.isAvailable

    suspend fun loadModel(info: LocalModelInfo) {
        inferenceProvider.loadModel(info)
    }

    fun unloadModel() = inferenceProvider.unload()
    fun cancelGeneration() = inferenceProvider.cancel()

    suspend fun submit(text: String): CoreReply {
        val normalized = text.trim()
        require(normalized.isNotEmpty()) { "Pesan tidak boleh kosong." }
        require(normalized.length <= MAX_INPUT_CHARS) { "Pesan terlalu panjang." }
        val id = UUID.randomUUID().toString()
        store.register(id, normalized)
        val plan = planner.plan(normalized)
        val modelReady = plan.requiresInference && inferenceProvider.isAvailable

        if (plan.requiresInference && !modelReady) {
            val message = "Pesan tersimpan secara lokal. Muat model GGUF yang lulus preflight untuk menjalankan AI offline."
            store.needsInput(id, "local_model_unavailable", message)
            return CoreReply(id, normalized, message, "NEEDS_INPUT")
        }

        store.start(id)
        try {
            val output = when (plan.intent) {
                PlannedIntent.STATUS, PlannedIntent.HELP -> {
                    val result = executor.execute(
                        taskId = id,
                        capability = requireNotNull(plan.capability),
                        operation = requireNotNull(plan.operation),
                        input = normalized,
                        risk = plan.risk,
                        offline = true
                    )
                    if (!result.completed) throw IllegalStateException(result.reason)
                    result.output.orEmpty()
                }
                PlannedIntent.MODEL_REQUIRED -> {
                    val decision = policyGate.authorize(
                        taskId = id,
                        capability = "inference.local",
                        operation = "generate",
                        risk = plan.risk,
                        offline = true,
                        estimatedCostMicros = 0
                    )
                    check(decision.allowed) { decision.reason }
                    inferenceProvider.generate(normalized, MAX_OUTPUT_TOKENS) { false }
                }
                PlannedIntent.UNSUPPORTED -> throw IllegalArgumentException("Intent is not supported.")
            }

            val capability = if (plan.requiresInference) "inference.local" else requireNotNull(plan.capability)
            val operation = if (plan.requiresInference) "generate" else requireNotNull(plan.operation)
            val evidence = evidenceVerifier.create(id, capability, operation, output)
            check(evidenceVerifier.verify(evidence, id)) { "Evidence verification failed." }
            store.complete(id, output, "sha256:" + evidence.sha256)
            return CoreReply(id, normalized, output, "COMPLETED")
        } catch (cancelled: CancellationException) {
            store.fail(id, "worker_interrupted", "Generasi dihentikan atau aplikasi dihentikan.")
            throw cancelled
        } catch (error: Exception) {
            store.fail(id, "runtime_exception", "Tugas gagal dengan aman: ${error::class.java.simpleName}.")
            return CoreReply(
                id,
                normalized,
                "Tugas gagal dengan aman: ${error::class.java.simpleName}. Tidak ada fallback jaringan yang dijalankan.",
                "FAILED"
            )
        }
    }

    fun history(): List<CoreReply> = store.history()

    override fun close() = inferenceProvider.close()

    companion object {
        private const val MAX_INPUT_CHARS = 4000
        private const val MAX_OUTPUT_TOKENS = 128
    }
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

    fun start(id: String) =
        transition(id, setOf("QUEUED"), "RUNNING", incrementAttempt = true)

    fun complete(id: String, assistantText: String, evidence: String) =
        transition(
            id, setOf("RUNNING"), "COMPLETED",
            assistantText = assistantText, evidenceRef = evidence
        )

    fun needsInput(id: String, error: String, assistantText: String) =
        transition(
            id, setOf("QUEUED"), "NEEDS_INPUT",
            assistantText = assistantText, errorKind = error
        )

    fun fail(id: String, error: String, assistantText: String) =
        transition(
            id, setOf("RUNNING"), "FAILED",
            assistantText = assistantText, errorKind = error
        )

    private fun transition(
        id: String,
        expected: Set<String>,
        next: String,
        assistantText: String? = null,
        evidenceRef: String? = null,
        errorKind: String? = null,
        incrementAttempt: Boolean = false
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

            val assignments = when {
                incrementAttempt -> "state=?,attempts=attempts+1,updated_at=?"
                next == "COMPLETED" -> "state=?,assistant_text=?,evidence_ref=?,updated_at=?"
                else -> "state=?,assistant_text=?,last_error_kind=?,updated_at=?"
            }
            val args = mutableListOf<Any>(next)
            when {
                incrementAttempt -> Unit
                next == "COMPLETED" -> {
                    args += assistantText.orEmpty()
                    args += evidenceRef.orEmpty()
                }
                else -> {
                    args += assistantText.orEmpty()
                    args += errorKind.orEmpty()
                }
            }
            args += System.currentTimeMillis()
            args += id
            args.addAll(expected)
            val placeholders = expected.joinToString(",") { "?" }
            db.execSQL(
                "UPDATE core_tasks SET $assignments WHERE task_id=? AND state IN ($placeholders)",
                args.toTypedArray()
            )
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
            put("assistant_text", "Tugas sebelumnya dihentikan ketika aplikasi tidak aktif.")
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
