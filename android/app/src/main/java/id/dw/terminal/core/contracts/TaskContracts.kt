package id.dw.terminal.core.contracts

/** Stable cross-language lifecycle names mirrored from dw_engine.task_ledger. */
enum class TaskState(val wireValue: String) {
    QUEUED("queued"),
    NEEDS_INPUT("needs_input"),
    RUNNING("running"),
    FAILED("failed"),
    BLOCKED("blocked"),
    COMPLETED("completed"),
    CANCELLED("cancelled");

    companion object {
        fun fromWire(value: String): TaskState =
            entries.firstOrNull { it.wireValue == value }
                ?: throw IllegalArgumentException("Unknown task state; fail closed.")
    }
}

enum class TaskRisk(val wireValue: String) {
    LOW("low"), NORMAL("normal"), HIGH("high"), CRITICAL("critical")
}

enum class FailureKind(val wireValue: String, val retryable: Boolean) {
    TRANSIENT_IO("transient_io", true),
    TIMEOUT("timeout", true),
    PROVIDER_UNAVAILABLE("provider_unavailable", true),
    RATE_LIMITED("rate_limited", true),
    WORKER_INTERRUPTED("worker_interrupted", true),
    CONNECTION_RESET("connection_reset", true),
    TEMPORARY_NETWORK("temporary_network", true),
    RUNTIME_EXCEPTION("runtime_exception", true),
    AUTHORIZATION("authorization", false),
    PROTECTED_PATH("protected_path", false),
    VALIDATION("validation", false),
    UNKNOWN("unknown", false);

    companion object {
        fun fromWire(value: String): FailureKind =
            entries.firstOrNull { it.wireValue == value } ?: UNKNOWN
    }
}

data class TaskEnvelope(
    val taskId: String,
    val idempotencyKey: String,
    val risk: TaskRisk,
    val approvalRequired: Boolean,
    val state: TaskState = TaskState.QUEUED,
    val attempts: Int = 0,
    val maxAttempts: Int = 2,
    val evidenceRef: String? = null
) {
    init {
        require(TASK_ID.matches(taskId)) { "Invalid task id." }
        require(IDEMPOTENCY_KEY.matches(idempotencyKey)) { "Invalid idempotency key." }
        require(attempts in 0..3 && maxAttempts in 1..3 && attempts <= maxAttempts) {
            "Task retry budget is outside the supported bound."
        }
        require(evidenceRef == null || (evidenceRef.length in 1..300 && !evidenceRef.contains('\n'))) {
            "Evidence reference is invalid."
        }
    }

    companion object {
        private val TASK_ID = Regex("[A-Za-z0-9_.:-]{1,96}")
        private val IDEMPOTENCY_KEY = Regex("[A-Za-z0-9_.:-]{1,128}")
    }
}

object TaskTransitions {
    private val allowed = mapOf(
        TaskState.QUEUED to setOf(TaskState.RUNNING, TaskState.NEEDS_INPUT, TaskState.CANCELLED),
        TaskState.NEEDS_INPUT to setOf(TaskState.RUNNING, TaskState.CANCELLED),
        TaskState.RUNNING to setOf(TaskState.COMPLETED, TaskState.FAILED, TaskState.BLOCKED, TaskState.CANCELLED),
        TaskState.FAILED to setOf(TaskState.QUEUED, TaskState.CANCELLED)
    )

    fun allAllowed(): Set<String> = allowed.flatMap { (from, destinations) ->
        destinations.map { to -> "${from.wireValue}>${to.wireValue}" }
    }.toSet()

    fun requireAllowed(from: TaskState, to: TaskState) {
        require(to in allowed[from].orEmpty()) {
            "Illegal task transition: ${from.wireValue} -> ${to.wireValue}"
        }
    }
}
