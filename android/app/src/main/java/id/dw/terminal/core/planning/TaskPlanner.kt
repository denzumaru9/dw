package id.dw.terminal.core.planning

import id.dw.terminal.core.contracts.TaskRisk

enum class PlannedIntent { STATUS, HELP, SUMMARIZE_AND_ACTIONS, MEMORY_SAVE, MEMORY_SEARCH, MODEL_REQUIRED, UNSUPPORTED }

data class GoalStep(
    val stepId: String,
    val capability: String,
    val operation: String,
    val risk: TaskRisk,
    val requiresInference: Boolean,
    val dependsOnStepId: String? = null,
    val instructionPrefix: String = ""
)

data class GoalGraph(val steps: List<GoalStep>) {
    init {
        require(steps.isNotEmpty() && steps.size <= MAX_GOAL_STEPS) {
            "Goal graph must contain between 1 and $MAX_GOAL_STEPS bounded steps."
        }
        val seen = mutableSetOf<String>()
        steps.forEachIndexed { index, step ->
            require(STEP_ID.matches(step.stepId)) { "Goal step id is invalid." }
            if (index == 0) {
                require(step.dependsOnStepId == null) { "First goal step cannot have a dependency." }
            } else {
                require(step.dependsOnStepId == steps[index - 1].stepId) {
                    "Phone Core currently accepts only a sequential, topologically ordered goal graph."
                }
            }
            require(seen.add(step.stepId)) { "Duplicate goal step id." }
        }
    }

    companion object {
        const val MAX_GOAL_STEPS = 8
        private val STEP_ID = Regex("[a-z0-9][a-z0-9_.-]{0,47}")
    }
}

data class TaskPlan(val intent: PlannedIntent, val goalGraph: GoalGraph) {
    val requiresInference: Boolean get() = goalGraph.steps.any { it.requiresInference }
    val capability: String? get() = goalGraph.steps.firstOrNull()?.capability
    val operation: String? get() = goalGraph.steps.firstOrNull()?.operation
    val risk: TaskRisk get() = goalGraph.steps.maxByOrNull { it.risk.ordinal }?.risk ?: TaskRisk.LOW
}

/** Deterministic bounded goal planning; model reasoning cannot add capabilities or steps. */
class TaskPlanner {
    fun plan(input: String): TaskPlan {
        val normalized = input.trim()
        val command = normalized.lowercase()
        if (command == "/remember" || command.startsWith("/remember ")) {
            return TaskPlan(
                PlannedIntent.MEMORY_SAVE,
                GoalGraph(listOf(GoalStep("memory-save", "memory.local", "append", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/recall" || command.startsWith("/recall ")) {
            return TaskPlan(
                PlannedIntent.MEMORY_SEARCH,
                GoalGraph(listOf(GoalStep("memory-search", "memory.local", "search", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/summarize-and-actions" || command.startsWith("/summarize-and-actions ")) {
            val steps = listOf(
                GoalStep("summarize-source", "inference.local", "generate", TaskRisk.NORMAL, true,
                    instructionPrefix = "Buat ringkasan faktual dan setia pada teks. Jangan menambah fakta.\n\nTEKS:\n"),
                GoalStep("derive-actions", "inference.local", "generate", TaskRisk.NORMAL, true,
                    dependsOnStepId = "summarize-source",
                    instructionPrefix = "Dari ringkasan berikut, susun daftar tindakan yang relevan. Pisahkan fakta dan saran.\n\nRINGKASAN:\n")
            )
            return TaskPlan(PlannedIntent.SUMMARIZE_AND_ACTIONS, GoalGraph(steps))
        }
        val step = when (command) {
            "/status" -> GoalStep("status", "core.status", "read", TaskRisk.LOW, false)
            "/help" -> GoalStep("help", "core.help", "read", TaskRisk.LOW, false)
            else -> GoalStep("local-generation", "inference.local", "generate", TaskRisk.NORMAL, true)
        }
        val intent = when (command) {
            "/status" -> PlannedIntent.STATUS
            "/help" -> PlannedIntent.HELP
            else -> PlannedIntent.MODEL_REQUIRED
        }
        return TaskPlan(intent, GoalGraph(listOf(step)))
    }
}
