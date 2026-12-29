package id.dw.terminal.core

import id.dw.terminal.core.brain.BrainEvidence
import id.dw.terminal.core.brain.BrainStatus
import id.dw.terminal.core.brain.DecisionAction
import id.dw.terminal.core.brain.ObjectiveState
import id.dw.terminal.core.brain.BrainStateReconciler
import id.dw.terminal.core.brain.BrainObjective
import id.dw.terminal.core.brain.ObjectiveRecord
import id.dw.terminal.core.brain.ObjectiveSnapshot
import id.dw.terminal.core.brain.BrainSnapshotCodec
import id.dw.terminal.core.contracts.FailureKind
import id.dw.terminal.core.contracts.TaskEnvelope
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.contracts.TaskState
import id.dw.terminal.core.contracts.TaskTransitions
import id.dw.terminal.core.execution.BoundedExecutor
import id.dw.terminal.core.memory.LocalConversationMemory
import id.dw.terminal.core.planning.GoalGraph
import id.dw.terminal.core.planning.GoalStep
import id.dw.terminal.core.planning.PlannedIntent
import id.dw.terminal.core.planning.TaskPlanner
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import id.dw.terminal.core.recovery.RecoveryAction
import id.dw.terminal.core.recovery.RecoveryCoordinator
import id.dw.terminal.core.validation.EvidenceVerifier
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlinx.coroutines.runBlocking
import java.util.Properties

class PhoneFirstCoreContractsTest {
    @Test fun sharedPhoneFirstGoldenFixtureMatchesKotlinContracts() {
        val fixture = Properties().apply {
            val stream = PhoneFirstCoreContractsTest::class.java.classLoader!!.getResourceAsStream("phone_first_contracts.properties")!!
            stream.use { load(it) }
        }
        fun values(key: String) = fixture.getProperty(key).split(',').toSet()

        assertEquals(values("task.states"), TaskState.entries.map { it.wireValue }.toSet())
        assertEquals(values("task.risks"), TaskRisk.entries.map { it.wireValue }.toSet())
        assertEquals(values("failure.retryable"), FailureKind.entries.filter { it.retryable }.map { it.wireValue }.toSet())
        assertEquals(values("failure.permanent"), FailureKind.entries.filterNot { it.retryable }.map { it.wireValue }.toSet())
        val capabilities = CapabilityRegistry.phoneCoreDefaults().all()
        assertEquals(values("capabilities"), capabilities.map { it.name }.toSet())
        capabilities.forEach { descriptor ->
            assertEquals(values("capability.${descriptor.name}.operations"), descriptor.operations)
        }
        assertEquals(values("approval.required_risks"), setOf(TaskRisk.HIGH.wireValue, TaskRisk.CRITICAL.wireValue))
        assertEquals(fixture.getProperty("memory.max_recent_turns").toInt(), LocalConversationMemory.DEFAULT_MAX_TURNS)
        assertEquals(fixture.getProperty("memory.max_prompt_chars").toInt(), LocalConversationMemory.DEFAULT_MAX_PROMPT_CHARS)
        val evidence = EvidenceVerifier().create("fixture-task", "core.status", "read", "ready")
        assertEquals(fixture.getProperty("evidence.algorithm"), "sha256")
        assertTrue(evidence.sha256.matches(Regex("[0-9a-f]{64}")))
    }
    @Test fun sharedBrainGoldenFixtureMatchesPythonAndPhoneCoreBounds() {
        val fixture = Properties().apply {
            val stream = PhoneFirstCoreContractsTest::class.java.classLoader!!.getResourceAsStream("phone_first_contracts.properties")!!
            stream.use { load(it) }
        }
        fun values(key: String) = fixture.getProperty(key).split(',').toSet()
        assertEquals(values("brain.statuses"), BrainStatus.entries.map { it.wireValue }.toSet())
        assertEquals(values("brain.decision_actions"), DecisionAction.entries.map { it.wireValue }.toSet())
        assertEquals(values("brain.objective_states"), ObjectiveState.entries.map { it.wireValue }.toSet())
        assertFalse(fixture.getProperty("brain.evidence.failed_records_allowed").toBoolean())
        runCatching {
            BrainEvidence("verified", "local:test", "a".repeat(64), "fixture", passed = false)
        }.onSuccess { error("Failed evidence was accepted by the Kotlin contract.") }
        assertEquals(
            fixture.getProperty("brain.journal.max_reconcile_events").toInt(),
            BrainStateReconciler.MAX_EVENTS
        )
        val planner = TaskPlanner()
        val deterministicPlan = planner.buildDeterministicPlan("Jelaskan rancangan offline.")
        assertTrue(deterministicPlan.length <= fixture.getProperty("planner.max_plan_chars").toInt())
        assertTrue(deterministicPlan.contains("DW BRAIN — DETERMINISTIC PLAN"))
        assertTrue(deterministicPlan.contains("Qwen dan model generatif nonaktif"))
        val conversation = planner.plan("tolong jelaskan ini")
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, conversation.intent)
        assertFalse(conversation.requiresInference)
        assertEquals("brain.conversation", conversation.capability)
        val oversized = ObjectiveSnapshot(
            (1..(fixture.getProperty("brain.objective.max_phone_snapshot_records").toInt() + 1)).map {
                ObjectiveRecord(BrainObjective("objective-$it", "Objective $it"))
            }
        )
        runCatching { BrainSnapshotCodec.encode(oversized) }
            .onSuccess { error("Phone Core snapshot exceeded its shared objective bound.") }
    }

    @Test fun taskAndIdempotencyIdentifierBoundsMatchPythonLedger() {
        val fixture = Properties().apply {
            val stream = PhoneFirstCoreContractsTest::class.java.classLoader!!.getResourceAsStream("phone_first_contracts.properties")!!
            stream.use { load(it) }
        }
        val taskLimit = fixture.getProperty("task.task_id_max_chars").toInt()
        val keyLimit = fixture.getProperty("task.idempotency_key_max_chars").toInt()
        assertEquals(taskLimit, TaskEnvelope("t".repeat(taskLimit), "key", TaskRisk.NORMAL, false).taskId.length)
        assertEquals(keyLimit, TaskEnvelope("task", "k".repeat(keyLimit), TaskRisk.NORMAL, false).idempotencyKey.length)
        runCatching {
            TaskEnvelope("t".repeat(taskLimit + 1), "key", TaskRisk.NORMAL, false)
        }.onSuccess { error("Task id above the Python ledger limit was accepted.") }
        runCatching {
            TaskEnvelope("task", "k".repeat(keyLimit + 1), TaskRisk.NORMAL, false)
        }.onSuccess { error("Idempotency key above the Python ledger limit was accepted.") }
    }

    @Test fun taskEnvelopeEnforcesSharedRetryBudget() {
        val fixture = Properties().apply {
            val stream = PhoneFirstCoreContractsTest::class.java.classLoader!!.getResourceAsStream("phone_first_contracts.properties")!!
            stream.use { load(it) }
        }
        val maximum = fixture.getProperty("task.max_attempts").toInt()
        val valid = TaskEnvelope("fixture-task", "fixture-idem", TaskRisk.NORMAL, false,
            attempts = maximum, maxAttempts = maximum)
        assertEquals(maximum, valid.maxAttempts)
        runCatching {
            TaskEnvelope("fixture-task-over", "fixture-idem-over", TaskRisk.NORMAL, false,
                attempts = 0, maxAttempts = maximum + 1)
        }.onSuccess { error("Retry budget above the shared maximum was accepted.") }
        runCatching {
            TaskEnvelope("fixture-attempt-over", "fixture-idem-attempt-over", TaskRisk.NORMAL, false,
                attempts = maximum + 1, maxAttempts = maximum)
        }.onSuccess { error("Attempts above the task retry budget were accepted.") }
    }

    @Test fun lifecycleTransitionsMatchSharedPythonContractAndAndroidExtension() {
        val fixture = Properties().apply {
            val stream = PhoneFirstCoreContractsTest::class.java.classLoader!!.getResourceAsStream("phone_first_contracts.properties")!!
            stream.use { load(it) }
        }
        val shared = fixture.getProperty("task.transitions.shared").split(',').toSet()
        val androidExtensions = fixture.getProperty("task.transitions.android_extensions").split(',').toSet()
        assertEquals(shared + androidExtensions, TaskTransitions.allAllowed())
    }

    @Test fun unknownLifecycleStateFailsClosed() {
        runCatching { TaskState.fromWire("unexpected") }.onSuccess { error("Unknown state accepted.") }
    }

    @Test fun illegalLifecycleTransitionIsRejected() {
        runCatching { TaskTransitions.requireAllowed(TaskState.COMPLETED, TaskState.RUNNING) }
            .onSuccess { error("Completed task was allowed to restart.") }
    }

    @Test fun plannerOnlyRoutesExplicitDeterministicCommands() {
        val planner = TaskPlanner()
        assertEquals(PlannedIntent.STATUS, planner.plan("/status").intent)
        assertEquals(PlannedIntent.HELP, planner.plan("/help").intent)
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, planner.plan("tolong jelaskan ini").intent)
    }

    @Test fun plannerRoutesRememberAndRecallToBoundedLocalMemory() {
        val planner = TaskPlanner()
        val save = planner.plan("/remember Simpan preferensi proyek")
        assertEquals(PlannedIntent.MEMORY_SAVE, save.intent)
        assertFalse(save.requiresInference)
        assertEquals("memory.local", save.capability)
        assertEquals("append", save.operation)

        val search = planner.plan("/RECALL preferensi")
        assertEquals(PlannedIntent.MEMORY_SEARCH, search.intent)
        assertFalse(search.requiresInference)
        assertEquals("memory.local", search.capability)
        assertEquals("search", search.operation)

        assertEquals(PlannedIntent.MEMORY_SAVE, planner.plan("/remember").intent)
        assertEquals(PlannedIntent.MEMORY_SEARCH, planner.plan("/recall").intent)
    }

    @Test fun plannerRoutesNaturalConversationToDeterministicBrain() {
        val plan = TaskPlanner().plan("tolong jelaskan ini")
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.conversation", plan.capability)
        assertEquals("reply", plan.operation)
    }

    @Test fun plannerRoutesPlanAndAskLocalToDeterministicBrain() {
        val planner = TaskPlanner()
        val plan = planner.plan("/plan tujuan uji")
        assertEquals(PlannedIntent.BRAIN_PLAN, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals("brain.coordinator", plan.capability)
        assertEquals("deterministic_plan", plan.operation)
        val alias = planner.plan("/ask-local jelaskan tujuan")
        assertEquals(PlannedIntent.BRAIN_CONVERSATION, alias.intent)
        assertFalse(alias.requiresInference)
        assertEquals("brain.conversation", alias.capability)
    }

    @Test fun plannerBuildsDeterministicSummaryAndActionStep() {
        val plan = TaskPlanner().plan("/summarize-and-actions Tolong evaluasi proposal ini")
        assertEquals(PlannedIntent.SUMMARIZE_AND_ACTIONS, plan.intent)
        assertFalse(plan.requiresInference)
        assertEquals(1, plan.goalGraph.steps.size)
        assertEquals("summarize-actions", plan.goalGraph.steps.single().stepId)
        assertEquals("brain.conversation", plan.capability)
        assertEquals("summarize_actions", plan.operation)
        assertEquals(TaskRisk.NORMAL, plan.risk)
    }

    @Test fun goalGraphRejectsInvalidDependenciesAndExcessSteps() {
        runCatching {
            GoalGraph(
                listOf(
                    GoalStep("first", "core.status", "read", TaskRisk.LOW, false),
                    GoalStep("second", "core.help", "read", TaskRisk.LOW, false, "unknown")
                )
            )
        }.onSuccess { error("Invalid dependency accepted.") }

        val tooMany = (0..GoalGraph.MAX_GOAL_STEPS).map { index ->
            GoalStep("step-$index", "core.status", "read", TaskRisk.LOW, false,
                if (index == 0) null else "step-${index - 1}")
        }
        runCatching { GoalGraph(tooMany) }.onSuccess { error("Unbounded graph accepted.") }
    }

    @Test fun policyRejectsShellAndAnyNonZeroCost() {
        val gate = PolicyGate(CapabilityRegistry.phoneCoreDefaults())
        assertFalse(gate.authorize("t1", "shell", "run", TaskRisk.LOW, true).allowed)
        assertFalse(gate.authorize("t1", "core.status", "read", TaskRisk.LOW, true, 1).allowed)
        assertTrue(gate.authorize("t1", "core.status", "read", TaskRisk.LOW, true).allowed)
    }

    @Test fun recoveryRetriesOnlyKnownTransientSideEffectFreeWork() {
        val coordinator = RecoveryCoordinator()
        val retryable = TaskEnvelope("task-1", "idem-1", TaskRisk.NORMAL, false,
            TaskState.FAILED, attempts = 1, maxAttempts = 2)
        assertEquals(RecoveryAction.RETRY,
            coordinator.decide(retryable, FailureKind.TIMEOUT, true, true).action)
        assertEquals(RecoveryAction.BLOCK,
            coordinator.decide(retryable, FailureKind.UNKNOWN, true, true).action)
        assertEquals(RecoveryAction.BLOCK,
            coordinator.decide(retryable, FailureKind.TIMEOUT, false, true).action)
    }

    @Test fun runtimeExceptionRetryRequiresBothEvidenceAndSideEffectProof() {
        val task = TaskEnvelope("task-runtime", "idem-runtime", TaskRisk.NORMAL, false,
            TaskState.FAILED, attempts = 1, maxAttempts = 2)
        val recovery = RecoveryCoordinator()
        assertEquals(RecoveryAction.RETRY,
            recovery.decide(task, FailureKind.RUNTIME_EXCEPTION, true, true).action)
        assertEquals(RecoveryAction.BLOCK,
            recovery.decide(task, FailureKind.RUNTIME_EXCEPTION, false, true).action)
        assertEquals(RecoveryAction.COLLECT_EVIDENCE,
            recovery.decide(task, FailureKind.RUNTIME_EXCEPTION, true, false).action)
    }

    @Test fun highRiskRecoveryRequiresOwnerControl() {
        val task = TaskEnvelope("task-2", "idem-2", TaskRisk.HIGH, true,
            TaskState.FAILED, attempts = 0, maxAttempts = 2)
        assertEquals(RecoveryAction.REQUEST_OWNER,
            RecoveryCoordinator().decide(task, FailureKind.TIMEOUT, true, true).action)
    }

    @Test fun runningTaskCanBeCancelledExplicitly() {
        TaskTransitions.requireAllowed(TaskState.RUNNING, TaskState.CANCELLED)
    }

    @Test fun executorRunsOnlyRegisteredAndPolicyAllowedHandlers() = runBlocking {
        val gate = PolicyGate(CapabilityRegistry.phoneCoreDefaults())
        val executor = BoundedExecutor(gate)
        executor.bind("core.status", "read") { _, _, _ -> "ready" }

        val allowed = executor.execute("task-4", "core.status", "read", "", TaskRisk.LOW, true)
        assertTrue(allowed.completed)
        assertEquals("ready", allowed.output)

        val denied = executor.execute("task-4", "shell", "run", "", TaskRisk.LOW, true)
        assertFalse(denied.completed)
    }

    @Test fun evidenceIsBoundToTaskAndContent() {
        val verifier = EvidenceVerifier()
        val evidence = verifier.create("task-3", "core.status", "read", "ready")
        assertTrue(verifier.verify(evidence, "task-3"))
        assertFalse(verifier.verify(evidence, "task-other"))
        assertFalse(verifier.verify(evidence.copy(output = "tampered"), "task-3"))
        assertFalse(verifier.verify(evidence.copy(capability = "core.help"), "task-3"))
        assertFalse(verifier.verify(evidence.copy(operation = "write"), "task-3"))
    }
}
