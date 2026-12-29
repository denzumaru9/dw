package id.dw.terminal.core.brain

import id.dw.terminal.core.contracts.TaskRisk

data class BrainRequirement(
    val id: String,
    val title: String,
    val dependsOn: Set<String> = emptySet(),
    val conflictsWith: Set<String> = emptySet(),
    val acceptance: List<String> = emptyList(),
    val risk: String = "normal"
) {
    init {
        require(id.matches(Regex("[A-Za-z0-9_.-]{1,96}")))
        require(title.isNotBlank() && title.length <= 300)
        require(dependsOn.none { it == id } && conflictsWith.none { it == id })
        require(risk in setOf("low", "normal", "high", "critical"))
        require(acceptance.size <= 32 && acceptance.all { it.isNotBlank() && it.length <= 300 })
    }
}

data class BrainProblemAnalysis(
    val ready: Boolean,
    val orderedIds: List<String>,
    val missingDependencies: Map<String, List<String>>,
    val conflicts: List<Pair<String, String>>,
    val dependencyCycles: List<List<String>>,
    val blockedByDependencies: List<String>
)

data class BrainCycleObservation(
    val status: BrainStatus,
    val taskCount: Int,
    val memoryEvents: Int,
    val unresolvedTasks: List<String>,
    val blockedTasks: List<String>,
    val acceptedTasks: List<String>,
    val objectiveCount: Int,
    val readyObjectiveCount: Int,
    val acceptedObjectiveCount: Int,
    val blockedObjectiveCount: Int,
    val capabilityHealth: List<String>
)

data class BrainCycleDecision(
    val action: DecisionAction,
    val objectiveId: String?,
    val reason: String
)

data class BrainControlCycleResult(
    val observation: BrainCycleObservation,
    val decision: BrainCycleDecision,
    val executionStarted: Boolean
)

/**
 * Kotlin port of UnifiedBrain's bounded observe -> reconcile -> decide -> checkpoint
 * control tick. It never launches work; every actual task still goes through Core.
 */
class BrainControlCycle(
    private val objectives: BrainObjectiveEngine,
    private val authorizeObjective: (BrainObjective) -> Boolean,
    private val appendJournal: (String, Map<String, String>) -> Unit
) {
    fun analyzeRequirements(
        requirements: List<BrainRequirement>,
        completedIds: Set<String> = emptySet()
    ): BrainProblemAnalysis {
        require(requirements.size <= MAX_REQUIREMENTS) { "Problem requirement set exceeds its bound." }
        require(requirements.map { it.id }.toSet().size == requirements.size) { "Duplicate requirement ID." }
        val byId = requirements.associateBy { it.id }
        val missing = requirements.mapNotNull { item ->
            val unresolved = item.dependsOn - byId.keys
            if (unresolved.isEmpty()) null else item.id to unresolved.sorted()
        }.toMap()
        val conflicts = requirements.flatMap { item ->
            item.conflictsWith.filter { it in byId && it != item.id }.map { other ->
                if (item.id < other) item.id to other else other to item.id
            }
        }.distinct().sortedWith(compareBy({ it.first }, { it.second }))
        require(completedIds.all { it in byId }) { "Completed requirement IDs must exist in the submitted graph." }
        val cycles = mutableListOf<List<String>>()
        val visiting = mutableListOf<String>()
        val visited = mutableSetOf<String>()
        fun visit(id: String) {
            if (id in visiting) {
                val cycle = visiting.dropWhile { it != id }.sorted()
                if (cycle.isNotEmpty() && cycle !in cycles) cycles += cycle
                return
            }
            if (id in visited) return
            visiting += id
            byId[id]?.dependsOn?.filter { it in byId }?.sorted()?.forEach(::visit)
            visiting.removeAt(visiting.lastIndex)
            visited += id
        }
        byId.keys.sorted().forEach(::visit)

        // Missing prerequisites stay as unresolved incoming edges; do not
        // accidentally mark a task ready merely because its dependency is absent.
        val indegree = requirements.associate { item ->
            item.id to item.dependsOn.count { it !in completedIds }
        }.toMutableMap()
        val dependents = mutableMapOf<String, MutableSet<String>>()
        requirements.forEach { item ->
            item.dependsOn.filter { it in byId }.forEach { dependency ->
                dependents.getOrPut(dependency) { mutableSetOf() }.add(item.id)
            }
        }
        val ready = java.util.PriorityQueue<String>()
        indegree.filter { (id, degree) -> degree == 0 && id !in completedIds }.keys.forEach(ready::add)
        val ordered = mutableListOf<String>()
        while (ready.isNotEmpty()) {
            val current = ready.remove()
            ordered += current
            dependents[current].orEmpty().sorted().forEach { child ->
                indegree[child] = (indegree[child] ?: 0) - 1
                if (indegree[child] == 0 && child !in completedIds) ready.add(child)
            }
        }
        val blocked = requirements.map { it.id }.filter { it !in completedIds && it !in ordered }
        val readyForExecution = missing.isEmpty() && conflicts.isEmpty() && cycles.isEmpty() && blocked.isEmpty()
        return BrainProblemAnalysis(readyForExecution, ordered, missing, conflicts, cycles.sortedBy { it.joinToString(",") }, blocked)
    }

    fun runCycle(
        taskCount: Int,
        reconciled: ReconciledBrainState,
        capabilityHealth: List<String>
    ): BrainControlCycleResult {
        require(taskCount >= 0 && capabilityHealth.size <= MAX_CAPABILITIES)
        val records = objectives.snapshot().records
        val allAccepted = records.isNotEmpty() && records.all { it.state == ObjectiveState.ACCEPTED }
        val ready = objectives.ready().sortedBy { it.objective.id }
        val decision = when {
            ready.isEmpty() && allAccepted -> BrainCycleDecision(
                DecisionAction.COMPLETE, null, "All registered objectives are accepted."
            )
            ready.isEmpty() -> BrainCycleDecision(
                DecisionAction.NEEDS_OWNER, null,
                "No objective is eligible; unresolved dependencies or active work remain."
            )
            !authorizeObjective(ready.first().objective) -> BrainCycleDecision(
                DecisionAction.BLOCK, ready.first().objective.id,
                "Objective is not authorized by the current Core policy."
            )
            else -> BrainCycleDecision(
                DecisionAction.CONTINUE, ready.first().objective.id,
                "Objective is dependency-ready and within current Core policy."
            )
        }
        val observation = BrainCycleObservation(
            status = when (decision.action) {
                DecisionAction.CONTINUE -> BrainStatus.READY
                DecisionAction.BLOCK -> BrainStatus.BLOCKED
                DecisionAction.NEEDS_OWNER -> BrainStatus.NEEDS_OWNER
                DecisionAction.COMPLETE -> BrainStatus.COMPLETE
            },
            taskCount = taskCount,
            memoryEvents = reconciled.memoryEvents,
            unresolvedTasks = reconciled.unresolvedTasks,
            blockedTasks = reconciled.blockedTasks,
            acceptedTasks = reconciled.acceptedTasks,
            objectiveCount = records.size,
            readyObjectiveCount = ready.size,
            acceptedObjectiveCount = records.count { it.state == ObjectiveState.ACCEPTED },
            blockedObjectiveCount = records.count { it.state == ObjectiveState.BLOCKED },
            capabilityHealth = capabilityHealth.toList()
        )
        appendJournal("unified_brain_observation", mapOf("task_count" to taskCount.toString()))
        appendJournal("unified_brain_decision", mapOf(
            "action" to decision.action.wireValue,
            "reason" to decision.reason,
            "objective_id" to (decision.objectiveId ?: "")
        ))
        appendJournal("unified_brain_control_cycle", mapOf(
            "status" to observation.status.wireValue,
            "execution_started" to "false"
        ))
        return BrainControlCycleResult(observation, decision, executionStarted = false)
    }

    companion object {
        const val MAX_REQUIREMENTS = 256
        const val MAX_CAPABILITIES = 64
    }
}
