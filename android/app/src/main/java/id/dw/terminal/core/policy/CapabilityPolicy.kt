package id.dw.terminal.core.policy

import id.dw.terminal.core.contracts.TaskRisk

data class CapabilityDescriptor(
    val name: String,
    val operations: Set<String>,
    val availableOffline: Boolean,
    val maximumRisk: TaskRisk,
    val domain: String = name.substringBefore('.'),
    val version: String = "1.0.0",
    val description: String = name
)

data class PolicyDecision(val allowed: Boolean, val reason: String)

fun interface OwnerApprovalVerifier {
    fun isApproved(taskId: String, approvalReference: String): Boolean
}

/** Explicit allowlist. Unknown operations and non-zero cost are denied by default. */
class CapabilityRegistry(descriptors: List<CapabilityDescriptor>) {
    private val entries = descriptors.associateBy { it.name }

    init {
        require(entries.size == descriptors.size) { "Duplicate capability descriptor." }
        descriptors.forEach { descriptor ->
            require(descriptor.name.matches(Regex("[a-z][a-z0-9_.-]{1,63}")))
            require(descriptor.operations.isNotEmpty())
            require(descriptor.operations.all { it.matches(Regex("[a-z][a-z0-9_.-]{0,63}")) })
            require(descriptor.domain.matches(Regex("[a-z][a-z0-9_.-]{0,31}")))
            require(descriptor.version.matches(Regex("[0-9]+\\.[0-9]+\\.[0-9]+")))
            require(descriptor.description.isNotBlank() && descriptor.description.length <= 240)
        }
    }

    fun find(name: String): CapabilityDescriptor? = entries[name]
    fun all(): List<CapabilityDescriptor> = entries.values.sortedBy { it.name }
    fun availableOfflineOperations(): List<String> = all()
        .filter { it.availableOffline }
        .flatMap { descriptor -> descriptor.operations.map { "${descriptor.name}/${it}" } }
        .sorted()

    companion object {
        fun phoneCoreDefaults() = CapabilityRegistry(
            listOf(
                CapabilityDescriptor("core.status", setOf("read"), true, TaskRisk.LOW),
                CapabilityDescriptor("core.help", setOf("read"), true, TaskRisk.LOW),
                CapabilityDescriptor("brain.conversation", setOf("reply", "summarize_actions"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("brain.reasoning", setOf("diagnose_failure", "structure_feedback"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("brain.engineering", setOf("review_source", "audit_source_bundle", "review_sql_migration", "extract_code", "verify_algorithm_readiness", "validate_patch_proposal", "verify_algorithm_sandbox", "coding_workflow"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("brain.coordinator", setOf("observe", "capability_inventory", "deterministic_plan", "health_report", "resource_report", "run_control_cycle", "analyze_problem", "self_model_report"), true, TaskRisk.LOW),
                CapabilityDescriptor("brain.governance", setOf("audit_policy", "authorize_operation"), true, TaskRisk.LOW),
                CapabilityDescriptor("brain.learning", setOf("list_candidates", "evaluate_candidate", "approve_candidate", "rollback_candidate"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("brain.knowledge", setOf("import_source_bundle"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("memory.local", setOf("append", "search", "verify_journal"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("memory.backup", setOf("export_encrypted", "restore_encrypted", "quarantine_conflicts", "list_quarantine"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("workspace.owner", setOf("grant_exact_document", "grant_repository_root", "recover_grants", "read_exact_document", "read_repository_tree", "revoke_grants"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("media.offline_asr", setOf("transcribe_on_device"), true, TaskRisk.NORMAL),
                CapabilityDescriptor("diagnostics.client", setOf("record_bug", "read_activity_log", "record_conversation_activity"), true, TaskRisk.LOW),
                CapabilityDescriptor("github.readonly", setOf("inspect_public_repo", "read_public_file"), false, TaskRisk.LOW),
                CapabilityDescriptor("memory.sync", setOf("enroll_installation", "revoke_installation", "list_installations", "sync_events"), false, TaskRisk.LOW),
            )
        )
    }
}

class PolicyGate(
    private val registry: CapabilityRegistry,
    private val approvalVerifier: OwnerApprovalVerifier? = null
) {
    fun capabilityDescriptors(): List<CapabilityDescriptor> = registry.all()
    fun availableOfflineOperations(): List<String> = registry.availableOfflineOperations()

    fun authorize(
        taskId: String,
        capability: String,
        operation: String,
        risk: TaskRisk,
        offline: Boolean,
        estimatedCostMicros: Long = 0,
        approvalReference: String? = null
    ): PolicyDecision {
        if (capability.equals("shell", true) || capability.contains("process", true)) {
            return PolicyDecision(false, "Arbitrary shell/process execution is not a phone Core capability.")
        }
        if (estimatedCostMicros != 0L) return PolicyDecision(false, "Non-zero-cost operations are disabled.")
        val descriptor = registry.find(capability)
            ?: return PolicyDecision(false, "Capability is not registered.")
        if (operation !in descriptor.operations) return PolicyDecision(false, "Operation is not declared.")
        if (offline && !descriptor.availableOffline) return PolicyDecision(false, "Capability requires network access.")
        if (risk.ordinal > descriptor.maximumRisk.ordinal) {
            return PolicyDecision(false, "Task risk exceeds the capability limit.")
        }
        if (risk == TaskRisk.HIGH || risk == TaskRisk.CRITICAL) {
            val approved = approvalReference?.let { reference ->
                runCatching { approvalVerifier?.isApproved(taskId, reference) == true }.getOrDefault(false)
            } ?: false
            if (!approved) return PolicyDecision(false, "Verified Owner approval is required.")
        }
        return PolicyDecision(true, "Allowed by explicit capability policy.")
    }
}


/** One phone-first authorization entry point shared by Core, workspace and media adapters. */
object PhoneCoreGovernance {
    private val gate by lazy { PolicyGate(CapabilityRegistry.phoneCoreDefaults()) }

    fun auditPolicy(): List<CapabilityDescriptor> = gate.capabilityDescriptors()

    fun authorizeOperation(
        capability: String,
        operation: String,
        risk: TaskRisk,
        offline: Boolean = true,
        estimatedCostMicros: Long = 0,
        approvalReference: String? = null
    ): PolicyDecision = gate.authorize(
        taskId = "phone-core-governance-audit",
        capability = capability,
        operation = operation,
        risk = risk,
        offline = offline,
        estimatedCostMicros = estimatedCostMicros,
        approvalReference = approvalReference
    )

    fun requireAllowed(capability: String, operation: String, risk: TaskRisk = TaskRisk.NORMAL) {
        val decision = gate.authorize(
            taskId = "phone-core-local-operation",
            capability = capability,
            operation = operation,
            risk = risk,
            offline = true,
            estimatedCostMicros = 0L
        )
        check(decision.allowed) { decision.reason }
    }
}
