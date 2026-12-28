package id.dw.terminal.core.brain

/** Wire-compatible subset of dw_engine.brain.contracts.Objective. */
enum class BrainStatus(val wireValue: String) {
    IDLE("idle"), OBSERVING("observing"), PLANNING("planning"),
    READY("ready"), BLOCKED("blocked"), NEEDS_OWNER("needs_owner"), COMPLETE("complete")
}

enum class DecisionAction(val wireValue: String) {
    CONTINUE("continue"), BLOCK("block"), NEEDS_OWNER("needs_owner"), COMPLETE("complete")
}

enum class ObjectiveState(val wireValue: String) {
    PENDING("pending"), READY("ready"), ACTIVE("active"), BLOCKED("blocked"), ACCEPTED("accepted")
}

data class BrainDecision(
    val action: DecisionAction,
    val reason: String,
    val objectiveId: String? = null,
    val evidence: Map<String, String> = emptyMap()
) {
    init {
        require(reason.isNotBlank()) { "A Brain decision requires an explanation." }
        require(evidence.size <= 64 && evidence.all { (key, value) ->
            key.isNotBlank() && key.length <= 128 && value.length <= 2048
        }) { "Brain decision evidence exceeds its bounded contract." }
    }
}

data class BrainObjective(
    val id: String,
    val title: String,
    val description: String = "",
    val acceptance: List<String> = emptyList(),
    val dependsOn: List<String> = emptyList(),
    val risk: String = "normal",
    val taskIds: List<String> = emptyList()
) {
    init {
        require(IDENTIFIER.matches(id)) { "Invalid objective id." }
        require(title.isNotBlank() && title.length <= 300) { "Objective title is required and bounded." }
        require(description.length <= 4000) { "Objective description exceeds its bound." }
        require(risk in RISKS) { "Unknown objective risk." }
        require(acceptance.size <= 32 && acceptance.all { it.isNotBlank() && it.length <= 300 }) {
            "Objective acceptance criteria are invalid."
        }
        require(dependsOn.size == dependsOn.toSet().size && dependsOn.all { IDENTIFIER.matches(it) }) {
            "Objective dependencies must be unique valid identifiers."
        }
        require(id !in dependsOn) { "An objective cannot depend on itself." }
        require(taskIds.size == taskIds.toSet().size && taskIds.all { IDENTIFIER.matches(it) }) {
            "Objective task links must be unique valid identifiers."
        }
    }

    companion object {
        private val IDENTIFIER = Regex("[A-Za-z0-9_.-]{1,96}")
        private val RISKS = setOf("low", "normal", "high", "critical")
    }
}

/** Evidence is a reference/digest only; trust comes from the injected verifier. */
data class BrainEvidence(
    val criterion: String,
    val source: String,
    val sha256: String,
    val verifier: String,
    val passed: Boolean = true
) {
    init {
        require(criterion.isNotBlank() && criterion.length <= 300) { "Evidence criterion is required." }
        require(source.isNotBlank() && source.length <= 1000) { "Evidence source is required." }
        require(sha256.matches(Regex("[0-9a-f]{64}"))) { "Evidence requires lowercase SHA-256." }
        require(verifier.isNotBlank() && verifier.length <= 200) { "Evidence verifier identity is required." }
        require(passed) { "Failed evidence cannot satisfy objective acceptance." }
    }
}

data class ObjectiveRecord(
    val objective: BrainObjective,
    val state: ObjectiveState = ObjectiveState.PENDING,
    val evidence: List<BrainEvidence> = emptyList()
)

data class ObjectiveSnapshot(val records: List<ObjectiveRecord>)

/**
 * Deterministic objective dependency/lifecycle engine ported from Python Brain.
 * Acceptance is impossible without a trusted evidence verifier.
 */
class BrainObjectiveEngine(
    objectives: Iterable<BrainObjective> = emptyList(),
    private val evidenceVerifier: ((BrainEvidence) -> Boolean)? = null
) {
    private val records = linkedMapOf<String, ObjectiveRecord>()

    init { addMany(objectives.toList()) }

    @Synchronized
    fun add(objective: BrainObjective) = addMany(listOf(objective))

    @Synchronized
    fun addMany(additions: List<BrainObjective>) {
        require(additions.size <= 256) { "Objective batch exceeds its bound." }
        val candidate = LinkedHashMap(records)
        require(candidate.size + additions.size <= 256) { "Objective graph exceeds its total bound." }
        additions.forEach { objective ->
            require(objective.id !in candidate) { "Duplicate objective: ${objective.id}" }
            candidate[objective.id] = ObjectiveRecord(objective)
        }
        validateGraph(candidate)
        records.clear()
        records.putAll(candidate)
    }

    @Synchronized
    fun get(id: String): ObjectiveRecord =
        records[id] ?: throw IllegalArgumentException("Unknown objective: $id")

    @Synchronized
    fun ready(): List<ObjectiveRecord> = records.keys.sorted().mapNotNull { id ->
        val record = records.getValue(id)
        if (record.state in setOf(ObjectiveState.PENDING, ObjectiveState.READY) &&
            record.objective.dependsOn.all { records[it]?.state == ObjectiveState.ACCEPTED }
        ) record else null
    }

    @Synchronized
    fun activate(id: String): ObjectiveRecord {
        val record = get(id)
        require(ready().any { it.objective.id == id }) { "Objective dependencies are not accepted." }
        return record.copy(state = ObjectiveState.ACTIVE).also { records[id] = it }
    }

    @Synchronized
    fun accept(id: String, evidence: List<BrainEvidence>): ObjectiveRecord {
        val record = get(id)
        require(record.state == ObjectiveState.ACTIVE) { "Only an active objective can be accepted." }
        require(evidence.isNotEmpty() && evidence.size <= 64) { "Structured acceptance evidence is required." }
        verifyEvidence(evidence)
        val criteria = evidence.filter { it.passed }.map { it.criterion }.toSet()
        require(evidence.all { it.passed } && criteria.containsAll(record.objective.acceptance)) {
            "Acceptance evidence is missing, failed, or incomplete."
        }
        require(record.objective.dependsOn.all { records[it]?.state == ObjectiveState.ACCEPTED }) {
            "Objective dependencies are not accepted."
        }
        return record.copy(state = ObjectiveState.ACCEPTED, evidence = evidence.toList())
            .also { records[id] = it }
    }

    @Synchronized
    fun snapshot(): ObjectiveSnapshot = ObjectiveSnapshot(
        records.keys.sorted().map { records.getValue(it) }
    )

    /** Atomically restore only a fully validated snapshot. */
    @Synchronized
    fun restore(snapshot: ObjectiveSnapshot) {
        require(snapshot.records.size <= 256) { "Objective snapshot exceeds its bound." }
        val restored = linkedMapOf<String, ObjectiveRecord>()
        snapshot.records.forEach { record ->
            require(record.objective.id !in restored) { "Duplicate objective in checkpoint." }
            require(record.evidence.size <= 64) { "Objective checkpoint evidence is invalid." }
            restored[record.objective.id] = record
        }
        validateGraph(restored)
        restored.values.forEach { record ->
            if (record.state == ObjectiveState.ACCEPTED) {
                require(record.evidence.isNotEmpty()) { "Accepted objective checkpoint is missing evidence." }
                verifyEvidence(record.evidence)
                val criteria = record.evidence.filter { it.passed }.map { it.criterion }.toSet()
                require(record.evidence.all { it.passed } && criteria.containsAll(record.objective.acceptance)) {
                    "Accepted objective checkpoint does not satisfy its acceptance criteria."
                }
            }
            if (record.state in setOf(ObjectiveState.ACTIVE, ObjectiveState.ACCEPTED)) {
                require(record.objective.dependsOn.all { restored[it]?.state == ObjectiveState.ACCEPTED }) {
                    "Active objective checkpoint has unaccepted dependencies."
                }
            }
        }
        records.clear()
        records.putAll(restored)
    }

    private fun verifyEvidence(evidence: List<BrainEvidence>) {
        val verifier = evidenceVerifier
            ?: throw IllegalStateException("No trusted evidence verifier is configured; acceptance is blocked.")
        evidence.forEach { fact ->
            val verified = try { verifier(fact) } catch (_: Exception) { false }
            require(verified) { "Evidence was not authenticated by the configured verifier." }
        }
    }

    private fun validateGraph(candidate: Map<String, ObjectiveRecord>) {
        candidate.values.forEach { record ->
            val missing = record.objective.dependsOn.filterNot { it in candidate }
            require(missing.isEmpty()) {
                "Unknown objective dependencies for ${record.objective.id}: ${missing.sorted()}"
            }
        }
        val visiting = mutableSetOf<String>()
        val visited = mutableSetOf<String>()
        fun visit(id: String) {
            require(id !in visiting) { "Objective dependency cycle detected." }
            if (id in visited) return
            visiting += id
            candidate.getValue(id).objective.dependsOn.sorted().forEach(::visit)
            visiting -= id
            visited += id
        }
        candidate.keys.sorted().forEach(::visit)
    }
}
