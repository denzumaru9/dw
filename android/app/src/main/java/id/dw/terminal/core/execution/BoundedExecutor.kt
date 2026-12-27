package id.dw.terminal.core.execution

import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.PolicyGate

fun interface CapabilityHandler {
    fun execute(input: String): String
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

    fun execute(
        taskId: String,
        capability: String,
        operation: String,
        input: String,
        risk: TaskRisk = TaskRisk.LOW,
        offline: Boolean = true
    ): ExecutionResult {
        if (input.length > MAX_INPUT_CHARS) return ExecutionResult(false, null, "Input exceeds the execution bound.")
        val decision = policy.authorize(taskId, capability, operation, risk, offline)
        if (!decision.allowed) return ExecutionResult(false, null, decision.reason)
        val handler = synchronized(this) { handlers[capability to operation] }
            ?: return ExecutionResult(false, null, "No trusted handler is bound.")
        return try {
            val output = handler.execute(input)
            if (output.length > MAX_OUTPUT_CHARS) ExecutionResult(false, null, "Handler output exceeds the execution bound.")
            else ExecutionResult(true, output, "Completed.")
        } catch (error: Exception) {
            ExecutionResult(false, null, "Handler failed: ${error::class.java.simpleName}")
        }
    }

    companion object {
        private const val MAX_INPUT_CHARS = 4000
        private const val MAX_OUTPUT_CHARS = 12000
    }
}
