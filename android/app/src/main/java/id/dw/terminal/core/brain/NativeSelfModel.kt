package id.dw.terminal.core.brain

import id.dw.terminal.core.policy.CapabilityDescriptor

/**
 * Evidence-bounded Android runtime identity and readiness report.
 * This is software introspection, not a claim of subjective consciousness.
 */
class NativeSelfModel {
    data class OperationHealth(
        val capability: String,
        val operation: String,
        val registered: Boolean,
        val bound: Boolean,
        val offline: Boolean,
        val healthy: Boolean
    )

    data class Readiness(
        val ownerSession: Boolean,
        val databaseIntegrity: String,
        val knowledgeJournalIntegrity: String,
        val unresolvedTasks: Int,
        val blockedTasks: Int,
        val invalidSnapshots: Int,
        val bootstrapMode: String,
        val ready: Boolean,
        val blockers: List<String>
    )

    data class Report(
        val identity: Map<String, String>,
        val operations: List<OperationHealth>,
        val readiness: Readiness,
        val knownLimits: List<String>
    ) {
        fun render(): String = buildString {
            append("DW SELF-MODEL · ANDROID CORE\n")
            identity.forEach { (key, value) -> append("$key: $value\n") }
            append("Registered offline operations: ").append(operations.count { it.offline }).append("\n")
            operations.forEach { item ->
                append("- ").append(item.capability).append('/').append(item.operation)
                    .append(" registered=").append(item.registered)
                    .append(" bound=").append(item.bound)
                    .append(" offline=").append(item.offline)
                    .append(" healthy=").append(item.healthy).append("\n")
            }
            append("\nSafe bootstrap readiness (read-only)\n")
            append("ready=").append(readiness.ready)
                .append("; mode=").append(readiness.bootstrapMode)
                .append("; database=").append(readiness.databaseIntegrity)
                .append("; knowledge_journal=").append(readiness.knowledgeJournalIntegrity)
                .append("; unresolved=").append(readiness.unresolvedTasks)
                .append("; blocked=").append(readiness.blockedTasks)
                .append("; invalid_snapshots=").append(readiness.invalidSnapshots).append("\n")
            readiness.blockers.forEach { append("BLOCKER: ").append(it).append("\n") }
            append("\nKnown limits\n")
            knownLimits.forEach { append("- ").append(it).append("\n") }
        }
    }

    fun inspect(
        descriptors: List<CapabilityDescriptor>,
        handlerHealth: String,
        ownerSessionActive: Boolean,
        databaseIntegrity: String,
        knowledgeJournalIntegrity: String,
        unresolvedTasks: Int,
        blockedTasks: Int,
        invalidSnapshots: Int,
        keystoreReady: Boolean
    ): Report {
        require(descriptors.size <= MAX_CAPABILITIES)
        require(unresolvedTasks >= 0 && blockedTasks >= 0 && invalidSnapshots >= 0)
        val health = parseHealth(handlerHealth)
        val operations = descriptors.sortedBy { it.name }.flatMap { descriptor ->
            descriptor.operations.sorted().map { operation ->
                val key = descriptor.name to operation
                val bound = health[key] == true
                OperationHealth(
                    capability = descriptor.name,
                    operation = operation,
                    registered = true,
                    bound = bound,
                    offline = descriptor.availableOffline,
                    healthy = descriptor.availableOffline && bound
                )
            }
        }
        val blockers = buildList {
            if (!ownerSessionActive) add("Owner session is not authenticated.")
            if (!databaseIntegrity.equals("ok", ignoreCase = true)) add("Core database integrity is not OK.")
            if (!knowledgeJournalIntegrity.equals("PASS", ignoreCase = true)) add("Knowledge provenance journal failed integrity verification.")
            if (invalidSnapshots > 0) add("One or more Brain snapshots failed integrity validation.")
            if (!keystoreReady) add("Android Keystore content key is unavailable; encrypted memory must remain locked.")
            operations.filter { it.offline && !it.bound }.forEach {
                add("Offline operation is declared but has no bound handler: ${it.capability}/${it.operation}.")
            }
        }.distinct().take(MAX_BLOCKERS)
        return Report(
            identity = linkedMapOf(
                "Name" to "DW",
                "Full name" to "Deterministic Worker",
                "Runtime" to "Phone-first Android Core",
                "Purpose" to "Owner-authorized offline reasoning, planning, engineering and memory",
                "Authority" to "Explicit Owner policy; capability registration grants no authority",
                "Inference" to "Native deterministic algorithms; external LLM/provider inference disabled"
            ),
            operations = operations,
            readiness = Readiness(
                ownerSession = ownerSessionActive,
                databaseIntegrity = databaseIntegrity,
                knowledgeJournalIntegrity = knowledgeJournalIntegrity,
                unresolvedTasks = unresolvedTasks,
                blockedTasks = blockedTasks,
                invalidSnapshots = invalidSnapshots,
                bootstrapMode = "OBSERVE_ONLY",
                ready = blockers.isEmpty(),
                blockers = blockers
            ),
            knownLimits = listOf(
                "Safe bootstrap is observational; this report never resets data, changes permissions, or migrates a database.",
                "A bound handler proves registration only; it does not prove every invocation succeeds.",
                "Static source analysis and proposal validation do not prove program correctness.",
                "Learning candidates remain untrusted until evidence-backed promotion is implemented.",
                "This operational self-model is not evidence of subjective consciousness."
            )
        )
    }

    private fun parseHealth(report: String): Map<Pair<String, String>, Boolean> {
        val result = mutableMapOf<Pair<String, String>, Boolean>()
        report.lineSequence().forEach { line ->
            val capability = Regex("""capability=([^ ]+)""").find(line)?.groupValues?.get(1) ?: return@forEach
            val bound = Regex("""bound=([^ ]*)""").find(line)?.groupValues?.get(1)
                ?.split(',')?.filter { it.isNotBlank() }.orEmpty()
            bound.forEach { result[capability to it] = true }
        }
        return result
    }

    companion object {
        private const val MAX_CAPABILITIES = 128
        private const val MAX_BLOCKERS = 128
    }
}
