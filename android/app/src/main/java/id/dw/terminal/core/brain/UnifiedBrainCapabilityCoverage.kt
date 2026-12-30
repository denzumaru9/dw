package id.dw.terminal.core.brain

import id.dw.terminal.core.policy.CapabilityDescriptor

enum class PythonParityState { MAPPED, PARTIAL, PLATFORM_SPECIFIC, UNAVAILABLE }

data class PythonCapabilityContract(
    val pythonModule: String,
    val androidCapability: String?,
    val operations: Set<String>,
    val state: PythonParityState,
    val gap: String
)

/** Single source-to-operation matrix for Unified Brain/Runtime parity and governance audits. */
object UnifiedBrainCapabilityCoverage {
    val contracts = listOf(
        PythonCapabilityContract("dw_engine.identity", "brain.coordinator", setOf("self_model_report"), PythonParityState.PARTIAL, "Android identity is explicit; full versioned Python identity parity remains."),
        PythonCapabilityContract("dw_engine.safe_bootstrap", "workspace.owner", setOf("grant_exact_document", "grant_repository_root", "recover_grants", "read_exact_document", "read_repository_tree", "revoke_grants"), PythonParityState.PARTIAL, "Android SAF persists Owner-scoped exact document and repository-root grants; bounded source inventory/read is implemented, while trusted multi-file patch writes remain separate."),
        PythonCapabilityContract("dw_engine.health", "brain.coordinator", setOf("health_report"), PythonParityState.PARTIAL, "Android database, Keystore and handler checks replace POSIX process checks."),
        PythonCapabilityContract("dw_engine.brain.registry", "brain.coordinator", setOf("capability_inventory"), PythonParityState.MAPPED, "Registry metadata is explicit and versioned."),
        PythonCapabilityContract("dw_engine.brain.governance", "brain.governance", setOf("audit_policy", "authorize_operation"), PythonParityState.PARTIAL, "Policy inventory and authorization queries are exposed; high/critical actions remain blocked without a trusted Owner approval verifier."),
        PythonCapabilityContract("dw_engine.brain.orchestration", "brain.coordinator", setOf("run_control_cycle"), PythonParityState.PARTIAL, "Control cycle observes and decides but does not autonomously launch work."),
        PythonCapabilityContract("dw_engine.brain.objectives", "brain.coordinator", setOf("deterministic_plan"), PythonParityState.PARTIAL, "Persistent snapshots and evidence gates exist; full decomposition parity remains."),
        PythonCapabilityContract("dw_engine.problem_analysis", "brain.coordinator", setOf("analyze_problem"), PythonParityState.PARTIAL, "Dependency, conflict and cycle analysis is deterministic; semantic extraction remains bounded."),
        PythonCapabilityContract("dw_engine.memory", "memory.local", setOf("append", "search", "verify_journal"), PythonParityState.PARTIAL, "Encrypted local store exists; portable backup and restore are separate."),
        PythonCapabilityContract("dw_engine.knowledge_backup", "memory.backup", setOf("export_encrypted", "restore_encrypted", "quarantine_conflicts", "list_quarantine"), PythonParityState.PLATFORM_SPECIFIC, "Android CoreStore export/restore uses AES-GCM passphrase wrapping and encrypted conflict quarantine; conflict adjudication remains Owner-gated."),
        PythonCapabilityContract("dw_engine.execution", "brain.engineering", setOf("coding_workflow"), PythonParityState.PARTIAL, "Owner-approved patch staging is implemented separately; compiler/test adapters are mandatory."),
        PythonCapabilityContract("dw_engine.validation", "brain.engineering", setOf("verify_algorithm_sandbox"), PythonParityState.PARTIAL, "Isolated algorithm validation exists; compiler/test validators must be registered for source patches."),
        PythonCapabilityContract("dw_engine.recovery", null, emptySet(), PythonParityState.PARTIAL, "Verified journal-prefix recovery is separate from task replay and does not auto-replay effects."),
        PythonCapabilityContract("dw_engine.github", "github.readonly", setOf("inspect_public_repo", "read_public_file"), PythonParityState.PARTIAL, "Read-only public repository adapter only."),
        PythonCapabilityContract("dw_engine.media", "media.offline_asr", setOf("transcribe_on_device"), PythonParityState.PARTIAL, "Android 12 on-device speech service is used without cloud fallback; availability depends on a locally installed recognition model."),
        PythonCapabilityContract("dw_engine.diagnostics", "diagnostics.client", setOf("record_bug", "read_activity_log", "record_conversation_activity"), PythonParityState.MAPPED, "Sanitized client failure events and task lifecycle events share the encrypted-device CoreStore ledger."),
        PythonCapabilityContract("dw_engine.learning", "brain.learning", setOf("list_candidates", "evaluate_candidate", "approve_candidate", "rollback_candidate"), PythonParityState.PARTIAL, "Evaluation evidence must be recorded by a trusted evaluator before Owner approval; persisted review history is append-only.")
    )

    data class Finding(
        val module: String,
        val missingCapability: String?,
        val missingOperations: Set<String>,
        val state: PythonParityState,
        val gap: String
    )

    fun audit(descriptors: List<CapabilityDescriptor>): List<Finding> {
        val byName = descriptors.associateBy { it.name }
        return contracts.map { contract ->
            val descriptor = contract.androidCapability?.let(byName::get)
            Finding(contract.pythonModule,
                if (contract.androidCapability != null && descriptor == null) contract.androidCapability else null,
                if (descriptor == null) contract.operations else contract.operations - descriptor.operations,
                contract.state,
                contract.gap)
        }
    }

    fun validateNoDuplicateOperationOwnership(): Boolean {
        val owners = mutableSetOf<Pair<String, String>>()
        return contracts.all { contract ->
            contract.operations.all { operation ->
                contract.androidCapability == null || owners.add(contract.androidCapability to operation)
            }
        }
    }
}
