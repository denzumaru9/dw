package id.dw.terminal.core.planning

import id.dw.terminal.core.contracts.TaskRisk

enum class PlannedIntent { STATUS, HELP, MODEL_REQUIRED, UNSUPPORTED }

data class TaskPlan(
    val intent: PlannedIntent,
    val capability: String?,
    val operation: String?,
    val risk: TaskRisk,
    val requiresInference: Boolean
)

/** Deterministic command routing only; natural-language reasoning belongs to a real model adapter. */
class TaskPlanner {
    fun plan(input: String): TaskPlan {
        val command = input.trim().lowercase()
        return when (command) {
            "/status" -> TaskPlan(PlannedIntent.STATUS, "core.status", "read", TaskRisk.LOW, false)
            "/help" -> TaskPlan(PlannedIntent.HELP, "core.help", "read", TaskRisk.LOW, false)
            else -> TaskPlan(PlannedIntent.MODEL_REQUIRED, "inference.local", "generate", TaskRisk.NORMAL, true)
        }
    }
}
