package id.dw.terminal.core.execution

import kotlinx.coroutines.CancellationException
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.PolicyGate

fun interface CapabilityHandler {
    suspend fun execute(input: String, cancellationRequested: () -> Boolean, onOutputDelta: (String) -> Unit): String
}

data class ExecutionResult(val completed: Boolean, val output: String?, val reason: String)

/** Executes only bound allowlisted handlers; it exposes no shell, reflection, or dynamic loading. */
class BoundedExecutor(private val policy: PolicyGate) {
    private val handlers = mutableMapOf<Pair<String, String>, CapabilityHandler>()

    @Synchronized
    fun bind(capability: String, operation: String, handler: CapabilityHandler) {
        require(handlers.putIfAbsent(capability to operation, handler) == null) {
            "Capability handler is already bound."
        }
    }

    /** Mirrors UnifiedBrain's orchestrator health report using actual local handler bindings. */
    fun healthReport(): String {
        val bound = synchronized(this) { handlers.keys.toSet() }
        return policy.capabilityDescriptors().joinToString("\n") { descriptor ->
            val boundOperations = descriptor.operations.filter { (descriptor.name to it) in bound }.sorted()
            val unboundOperations = (descriptor.operations - boundOperations.toSet()).sorted()
            "capability=${descriptor.name} offline=${descriptor.availableOffline} " +
                "bound=${boundOperations.joinToString(",")} " +
                "unbound=${unboundOperations.joinToString(",")} " +
                "healthy=${descriptor.availableOffline && unboundOperations.isEmpty()}"
        }
    }

    suspend fun execute(
        taskId: String,
        capability: String,
        operation: String,
        input: String,
        risk: TaskRisk = TaskRisk.LOW,
        offline: Boolean = true,
        approvalReference: String? = null,
        cancellationRequested: () -> Boolean = { false },
        onOutputDelta: (String) -> Unit = {}
    ): ExecutionResult {
        val inputLimit = when {
            capability == "brain.coordinator" && operation == "analyze_problem" -> MAX_PROBLEM_INPUT_CHARS
            capability == "brain.engineering" && operation == "verify_algorithm_sandbox" -> MAX_SANDBOX_INPUT_CHARS
            capability == "brain.engineering" && operation in setOf("audit_source_bundle", "extract_code", "validate_patch_proposal", "coding_workflow") -> MAX_SOURCE_INPUT_CHARS
            capability == "brain.knowledge" && operation == "import_source_bundle" -> MAX_SOURCE_INPUT_CHARS
            capability == "brain.engineering" && operation in setOf("review_source", "review_sql_migration") -> MAX_ENGINEERING_INPUT_CHARS
            else -> MAX_INPUT_CHARS
        }
        if (input.length > inputLimit) {
            return ExecutionResult(false, null, "Input exceeds the execution bound for this registered operation.")
        }
        val decision = policy.authorize(
            taskId = taskId,
            capability = capability,
            operation = operation,
            risk = risk,
            offline = offline,
            estimatedCostMicros = 0,
            approvalReference = approvalReference
        )
        if (!decision.allowed) return ExecutionResult(false, null, decision.reason)
        val handler = synchronized(this) { handlers[capability to operation] }
            ?: return ExecutionResult(false, null, "No trusted handler is bound.")
        return try {
            val output = handler.execute(input, cancellationRequested, onOutputDelta)
            val outputLimit = when {
                capability == "brain.engineering" && operation == "extract_code" -> MAX_SOURCE_INPUT_CHARS
                capability == "brain.engineering" -> MAX_ENGINEERING_OUTPUT_CHARS
                else -> MAX_OUTPUT_CHARS
            }
            if (output.length > outputLimit) {
                ExecutionResult(false, null, "Handler output exceeds the execution bound.")
            } else {
                ExecutionResult(true, output, "Completed.")
            }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            ExecutionResult(false, null, "Handler failed: ${error::class.java.simpleName}")
        }
    }

    companion object {
        private const val MAX_INPUT_CHARS = 4000
        private const val MAX_ENGINEERING_INPUT_CHARS = 25_000
        private const val MAX_SOURCE_INPUT_CHARS = 100_000
        private const val MAX_SANDBOX_INPUT_CHARS = 32_000
        private const val MAX_PROBLEM_INPUT_CHARS = 25_000
        private const val MAX_OUTPUT_CHARS = 12_000
        private const val MAX_ENGINEERING_OUTPUT_CHARS = 30_000
    }
}
