package id.dw.terminal.core.recovery

import id.dw.terminal.core.contracts.FailureKind
import id.dw.terminal.core.contracts.TaskEnvelope
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.contracts.TaskState

enum class RecoveryAction { RETRY, BLOCK, REQUEST_OWNER, COLLECT_EVIDENCE }

data class RecoveryDecision(val action: RecoveryAction, val reason: String)

/** Restart recovery is fail-closed and never replays a task with unknown side effects. */
class RecoveryCoordinator {
    fun decide(
        task: TaskEnvelope,
        failureKind: FailureKind,
        sideEffectFree: Boolean,
        evidenceAvailable: Boolean
    ): RecoveryDecision {
        if (task.risk == TaskRisk.HIGH || task.risk == TaskRisk.CRITICAL) {
            return RecoveryDecision(RecoveryAction.REQUEST_OWNER, "High-risk work requires Owner control.")
        }
        if (!evidenceAvailable) {
            return RecoveryDecision(RecoveryAction.COLLECT_EVIDENCE, "Recovery evidence is incomplete.")
        }
        if (!sideEffectFree) {
            return RecoveryDecision(RecoveryAction.BLOCK, "Unknown side effects prevent automatic replay.")
        }
        if (task.state != TaskState.FAILED || !failureKind.retryable || task.attempts >= task.maxAttempts) {
            return RecoveryDecision(RecoveryAction.BLOCK, "Failure is not retryable or the retry budget is exhausted.")
        }
        return RecoveryDecision(RecoveryAction.RETRY, "Known transient failure; retry budget remains.")
    }
}
