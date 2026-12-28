package id.dw.terminal.core.brain

/** Normalized immutable view of a persisted Brain journal event. */
data class BrainJournalEvent(
    val sequence: Long,
    val kind: String,
    val taskId: String? = null
) {
    init {
        require(sequence > 0) { "Journal sequence must be positive." }
        require(kind.isNotBlank() && kind.length <= 120) { "Journal event kind is invalid." }
        require(taskId == null || (taskId.isNotBlank() && taskId.length <= 96)) {
            "Journal task identifier is invalid."
        }
    }
}

data class ReconciledBrainState(
    val memoryEvents: Int,
    val latestEventKind: String?,
    val unresolvedTasks: List<String>,
    val blockedTasks: List<String>,
    val acceptedTasks: List<String>,
    val cancelledTasks: List<String>,
    val checkpointAvailable: Boolean
)

/** Pure Kotlin port of dw_engine.brain.state.GlobalStateReconciler. */
class BrainStateReconciler {
    fun reconcile(events: Iterable<BrainJournalEvent>): ReconciledBrainState {
        val tasks = mutableMapOf<String, String>()
        var count = 0
        var latest: String? = null
        var checkpoint = false
        var previousSequence = 0L
        for (event in events) {
            require(count < MAX_EVENTS) { "Brain journal exceeds the reconciliation bound." }
            require(event.sequence > previousSequence) { "Brain journal sequence is not strictly increasing." }
            previousSequence = event.sequence
            count += 1
            latest = event.kind
            val taskId = event.taskId
            if (taskId != null) {
                // Exact Python GlobalStateReconciler event mapping. Android-only
                // lifecycle extensions are intentionally not promoted to Python parity.
                when (event.kind) {
                    "pipeline_started", "task_started" -> tasks[taskId] = "unresolved"
                    "pipeline_accepted", "task_accepted" -> tasks[taskId] = "accepted"
                    "pipeline_blocked", "task_blocked", "pipeline_failed" -> tasks[taskId] = "blocked"
                }
            }
            if (event.kind == "unified_brain_checkpoint") checkpoint = true
        }
        return ReconciledBrainState(
            memoryEvents = count,
            latestEventKind = latest,
            unresolvedTasks = tasks.filterValues { it == "unresolved" }.keys.sorted(),
            blockedTasks = tasks.filterValues { it == "blocked" }.keys.sorted(),
            acceptedTasks = tasks.filterValues { it == "accepted" }.keys.sorted(),
            cancelledTasks = tasks.filterValues { it == "cancelled" }.keys.sorted(),
            checkpointAvailable = checkpoint
        )
    }

    companion object { const val MAX_EVENTS = 100_000 }
}
