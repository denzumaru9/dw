package id.dw.terminal.core.planning

import id.dw.terminal.core.brain.BrainNaturalReplies
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.brain.BrainConversationEngine

enum class PlannedIntent { LEARNING_LIFECYCLE, STATUS, HELP, SUMMARIZE_AND_ACTIONS, MEMORY_SAVE, MEMORY_SEARCH, KNOWLEDGE_JOURNAL, DIAGNOSE_FAILURE, STRUCTURE_FEEDBACK, BRAIN_CONVERSATION, SOURCE_REVIEW, REPOSITORY_AUDIT, ARCHITECTURE_ANALYSIS, SQL_MIGRATION_REVIEW, CODE_EXTRACTION, KNOWLEDGE_IMPORT, ALGORITHM_VERIFICATION, PATCH_PROPOSAL_VALIDATION, CODING_WORKFLOW, SELF_MODEL, BRAIN_STATUS, CAPABILITY_INVENTORY, CAPABILITY_HEALTH, GOVERNANCE_AUDIT, GOVERNANCE_AUTHORIZE, BRAIN_CONTROL_CYCLE, BRAIN_PROBLEM_ANALYSIS, BRAIN_PLAN, GITHUB_REPO_INSPECTION, GITHUB_FILE_READ, MEMORY_ENROLLMENT, MEMORY_REVOCATION, MEMORY_SYNC, UNSUPPORTED }

data class GoalStep(
    val stepId: String,
    val capability: String,
    val operation: String,
    val risk: TaskRisk,
    val requiresInference: Boolean,
    val dependsOnStepId: String? = null,
    val instructionPrefix: String = "",
    /** Multiple prerequisite edges mirror Python Brain Objective.depends_on. */
    val dependsOnStepIds: List<String> = dependsOnStepId?.let { listOf(it) } ?: emptyList()
)

data class GoalGraph(val steps: List<GoalStep>) {
    init {
        require(steps.isNotEmpty() && steps.size <= MAX_GOAL_STEPS) {
            "Goal graph must contain between 1 and $MAX_GOAL_STEPS bounded steps."
        }
        val positions = steps.mapIndexed { index, step -> step.stepId to index }.toMap()
        require(positions.size == steps.size) { "Duplicate goal step id." }
        steps.forEachIndexed { index, step ->
            require(STEP_ID.matches(step.stepId)) { "Goal step id is invalid." }
            require(step.dependsOnStepIds.size <= MAX_GOAL_STEPS &&
                step.dependsOnStepIds.size == step.dependsOnStepIds.toSet().size
            ) { "Goal step dependencies must be bounded and unique." }
            require(step.dependsOnStepId == null || step.dependsOnStepId in step.dependsOnStepIds) {
                "Legacy dependency field must be represented in the dependency list."
            }
            step.dependsOnStepIds.forEach { dependency ->
                val dependencyIndex = positions[dependency]
                    ?: throw IllegalArgumentException("Unknown goal dependency: $dependency")
                require(dependency != step.stepId && dependencyIndex < index) {
                    "Goal graph must be supplied in deterministic topological order without cycles."
                }
            }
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

/** Bounded deterministic planning; no model-generated plan or inference adapter is used. */
class TaskPlanner(
    private val classifyTaskIntent: (String) -> Pair<String, String> = BrainConversationEngine()::classifyTaskIntent
) {
    fun buildDeterministicPlan(input: String): String {
        val request = input.trim().removePrefix("/plan").removePrefix("/ask-local").trim()
        require(request.isNotBlank()) { "Sertakan tujuan setelah /plan." }
        require(request.length <= MAX_PLAN_INPUT_CHARS) { "Tujuan rencana melebihi batas input DW Brain." }
        val intent = classifyTaskIntent(request).first
        val steps = if (intent == "code" || intent == "review") {
            listOf(
                "Tetapkan tujuan perubahan, bahasa, ruang lingkup, dan kriteria penerimaan.",
                "Minta atau gunakan source bundle yang dipilih Owner; jangan mengasumsikan akses repository.",
                "Petakan file dan dependensi melalui audit source lokal.",
                "Lakukan review statis dan identifikasi risiko serta bagian yang belum diketahui.",
                "Susun rekomendasi perubahan yang dapat ditinjau; jangan menulis atau menjalankan patch otomatis.",
                "Verifikasi bukti yang tersedia dan tandai validasi runtime yang belum dilakukan."
            )
        } else {
            listOf(
                "Pahami tujuan dan pisahkan fakta yang tersedia dari asumsi.",
                "Ambil konteks percakapan dan knowledge lokal yang relevan.",
                "Pilih operasi deterministik yang terdaftar pada DW Core/Brain.",
                "Jalankan hanya operasi offline yang diizinkan; minta klarifikasi jika konteks tidak cukup.",
                "Verifikasi hasil menggunakan evidence dan aturan lifecycle Core.",
                "Simpan hasil serta status terminal pada task ledger."
            )
        }
        return buildString {
            append("DW BRAIN — DETERMINISTIC PLAN\n")
            append("Intent: ").append(intent).append("\n")
            append("Mode: Core/Brain lokal; Qwen dan model generatif nonaktif.\n")
            steps.forEachIndexed { index, step ->
                append(index + 1).append(". ").append(step).append("\n")
            }
            append("Rencana ini tidak memberi izin tambahan dan tidak mengklaim pekerjaan yang belum dilakukan.")
        }.take(MAX_DETERMINISTIC_PLAN_CHARS)
    }

    fun plan(input: String, understanding: BrainConversationEngine.Understanding? = null): TaskPlan {
        val normalized = input.trim()
        val command = normalized.lowercase()
        if (command == "/remember" || command.startsWith("/remember ")) {
            return TaskPlan(
                PlannedIntent.MEMORY_SAVE,
                GoalGraph(listOf(GoalStep("memory-save", "memory.local", "append", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/knowledge-journal") {
            return TaskPlan(
                PlannedIntent.KNOWLEDGE_JOURNAL,
                GoalGraph(listOf(GoalStep("knowledge-journal", "memory.local", "verify_journal", TaskRisk.LOW, false)))
            )
        }
        if (command == "/recall" || command.startsWith("/recall ")) {
            return TaskPlan(
                PlannedIntent.MEMORY_SEARCH,
                GoalGraph(listOf(GoalStep("memory-search", "memory.local", "search", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/diagnose" || command.startsWith("/diagnose ")) {
            return TaskPlan(
                PlannedIntent.DIAGNOSE_FAILURE,
                GoalGraph(listOf(GoalStep("diagnose-failure", "brain.reasoning", "diagnose_failure", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/structure-feedback" || command.startsWith("/structure-feedback ")) {
            return TaskPlan(
                PlannedIntent.STRUCTURE_FEEDBACK,
                GoalGraph(listOf(GoalStep("structure-feedback", "brain.reasoning", "structure_feedback", TaskRisk.NORMAL, false)))
            )
        }

        if (command == "/governance") {
            return TaskPlan(
                PlannedIntent.GOVERNANCE_AUDIT,
                GoalGraph(listOf(GoalStep("governance-audit", "brain.governance", "audit_policy", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/authorize-check")) {
            return TaskPlan(
                PlannedIntent.GOVERNANCE_AUTHORIZE,
                GoalGraph(listOf(GoalStep("governance-authorize", "brain.governance", "authorize_operation", TaskRisk.LOW, false)))
            )
        }
        if (command == "/memory-devices") {
            return TaskPlan(PlannedIntent.MEMORY_SYNC, GoalGraph(listOf(GoalStep("memory-devices", "memory.sync", "list_installations", TaskRisk.LOW, false))))
        }
        if (command == "/memory-sync") {
            return TaskPlan(
                PlannedIntent.MEMORY_SYNC,
                GoalGraph(listOf(GoalStep("memory-sync", "memory.sync", "sync_events", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/memory-revoke")) {
            return TaskPlan(
                PlannedIntent.MEMORY_REVOCATION,
                GoalGraph(listOf(GoalStep("memory-revocation", "memory.sync", "revoke_installation", TaskRisk.LOW, false)))
            )
        }
        if (command == "/memory-enroll") {
            return TaskPlan(
                PlannedIntent.MEMORY_ENROLLMENT,
                GoalGraph(listOf(GoalStep("memory-enrollment", "memory.sync", "enroll_installation", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/github-repo")) {
            return TaskPlan(
                PlannedIntent.GITHUB_REPO_INSPECTION,
                GoalGraph(listOf(GoalStep("github-repo-read", "github.readonly", "inspect_public_repo", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/github-file")) {
            return TaskPlan(
                PlannedIntent.GITHUB_FILE_READ,
                GoalGraph(listOf(GoalStep("github-file-read", "github.readonly", "read_public_file", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/code-engine")) {
            return TaskPlan(
                PlannedIntent.CODING_WORKFLOW,
                GoalGraph(listOf(GoalStep("coding-workflow", "brain.engineering", "coding_workflow", TaskRisk.NORMAL, false)))
            )
        }
        if (command.startsWith("/review")) {
            return TaskPlan(
                PlannedIntent.SOURCE_REVIEW,
                GoalGraph(listOf(GoalStep("source-review", "brain.engineering", "review_source", TaskRisk.NORMAL, false)))
            )
        }
        if (command.startsWith("/repo-audit")) {
            return TaskPlan(
                PlannedIntent.REPOSITORY_AUDIT,
                GoalGraph(listOf(GoalStep("repository-audit", "brain.engineering", "audit_source_bundle", TaskRisk.NORMAL, false)))
            )
        }
        if (command.startsWith("/architecture")) {
            return TaskPlan(
                PlannedIntent.ARCHITECTURE_ANALYSIS,
                GoalGraph(listOf(GoalStep("architecture-analysis", "brain.engineering", "audit_source_bundle", TaskRisk.NORMAL, false)))
            )
        }
        if (command.startsWith("/sql-review")) {
            return TaskPlan(
                PlannedIntent.SQL_MIGRATION_REVIEW,
                GoalGraph(listOf(GoalStep("sql-migration-review", "brain.engineering", "review_sql_migration", TaskRisk.NORMAL, false)))
            )
        }
        if (command.startsWith("/extract-code")) {
            return TaskPlan(
                PlannedIntent.CODE_EXTRACTION,
                GoalGraph(listOf(GoalStep("code-extraction", "brain.engineering", "extract_code", TaskRisk.LOW, false)))
            )
        }
        if (command.startsWith("/validate-patch-proposal")) {
            return TaskPlan(
                PlannedIntent.PATCH_PROPOSAL_VALIDATION,
                GoalGraph(listOf(GoalStep("patch-proposal-validation", "brain.engineering", "validate_patch_proposal", TaskRisk.NORMAL, false)))
            )
        }
        if (command == "/plan" || command.startsWith("/plan ") || command.startsWith("/plan\n")) {
            return TaskPlan(PlannedIntent.BRAIN_PLAN,
                GoalGraph(listOf(GoalStep("brain-deterministic-plan", "brain.coordinator", "deterministic_plan", TaskRisk.LOW, false))))
        }
        if (command == "/ask-local" || command.startsWith("/ask-local ") || command.startsWith("/ask-local\n")) {
            return TaskPlan(PlannedIntent.BRAIN_CONVERSATION,
                GoalGraph(listOf(GoalStep("brain-local-alias", "brain.conversation", "reply", TaskRisk.NORMAL, false))))
        }
        if (command.startsWith("/knowledge-import")) {
            return TaskPlan(PlannedIntent.KNOWLEDGE_IMPORT,
                GoalGraph(listOf(GoalStep("knowledge-import", "brain.knowledge", "import_source_bundle", TaskRisk.NORMAL, false))))
        }
        if (command.startsWith("/algorithm-verify")) {
            return TaskPlan(PlannedIntent.ALGORITHM_VERIFICATION,
                GoalGraph(listOf(GoalStep("algorithm-verification", "brain.engineering", "verify_algorithm_sandbox", TaskRisk.NORMAL, false))))
        }
        if (command == "/self-model") {
            return TaskPlan(PlannedIntent.SELF_MODEL,
                GoalGraph(listOf(GoalStep("self-model-report", "brain.coordinator", "self_model_report", TaskRisk.LOW, false))))
        }
        if (command == "/brain-status") {
            return TaskPlan(PlannedIntent.BRAIN_STATUS,
                GoalGraph(listOf(GoalStep("brain-observe", "brain.coordinator", "observe", TaskRisk.LOW, false))))
        }
        if (command == "/capabilities") {
            return TaskPlan(PlannedIntent.CAPABILITY_INVENTORY,
                GoalGraph(listOf(GoalStep("capability-inventory", "brain.coordinator", "capability_inventory", TaskRisk.LOW, false))))
        }
        if (command == "/learning-status") {
            return TaskPlan(PlannedIntent.LEARNING_LIFECYCLE, GoalGraph(listOf(GoalStep("learning-status", "brain.learning", "list_candidates", TaskRisk.LOW, false))))
        }
        if (command.startsWith("/learning-approve ")) {
            return TaskPlan(PlannedIntent.LEARNING_LIFECYCLE, GoalGraph(listOf(GoalStep("learning-approve", "brain.learning", "approve_candidate", TaskRisk.NORMAL, false))))
        }
        if (command.startsWith("/learning-rollback ")) {
            return TaskPlan(PlannedIntent.LEARNING_LIFECYCLE, GoalGraph(listOf(GoalStep("learning-rollback", "brain.learning", "rollback_candidate", TaskRisk.NORMAL, false))))
        }
        if (command == "/resource-status") {
            return TaskPlan(PlannedIntent.CAPABILITY_HEALTH, GoalGraph(listOf(GoalStep("resource-status", "brain.coordinator", "resource_report", TaskRisk.LOW, false))))
        }
        if (command == "/capability-health") {
            return TaskPlan(PlannedIntent.CAPABILITY_HEALTH,
                GoalGraph(listOf(GoalStep("capability-health", "brain.coordinator", "health_report", TaskRisk.LOW, false))))
        }
        if (command == "/brain-cycle") {
            return TaskPlan(PlannedIntent.BRAIN_CONTROL_CYCLE,
                GoalGraph(listOf(GoalStep("brain-control-cycle", "brain.coordinator", "run_control_cycle", TaskRisk.LOW, false))))
        }
        if (command.startsWith("/brain-analyze")) {
            return TaskPlan(PlannedIntent.BRAIN_PROBLEM_ANALYSIS,
                GoalGraph(listOf(GoalStep("brain-problem-analysis", "brain.coordinator", "analyze_problem", TaskRisk.LOW, false))))
        }
        if (command == "/summarize-and-actions" || command.startsWith("/summarize-and-actions ")) {
            return TaskPlan(
                PlannedIntent.SUMMARIZE_AND_ACTIONS,
                GoalGraph(listOf(
                    GoalStep(
                        "summarize-actions",
                        "brain.conversation",
                        "summarize_actions",
                        TaskRisk.NORMAL,
                        false
                    )
                ))
            )
        }

        val requestIntent = understanding?.requestIntent ?: classifyTaskIntent(normalized).first
        val explicitCodeTask = (requestIntent == "code" || requestIntent == "review") &&
            !BrainNaturalReplies.isCreativeRequest(normalized) &&
            id.dw.terminal.core.brain.BrainNeuralWriter.topic(normalized) == null
        if (explicitCodeTask) {
            return TaskPlan(PlannedIntent.BRAIN_PLAN,
                GoalGraph(listOf(GoalStep("engineering-deterministic-plan", "brain.coordinator", "deterministic_plan", TaskRisk.LOW, false))))
        }

        val naturalStatus = command in setOf("status dw", "status core", "bagaimana status dw", "cek status dw")
        val naturalHelp = command in setOf("bantuan", "help", "tolong jelaskan kemampuan dw", "apa yang bisa dilakukan dw")
        val step = when {
            command == "/status" || naturalStatus ->
                GoalStep("status", "core.status", "read", TaskRisk.LOW, false)
            command == "/help" || naturalHelp ->
                GoalStep("help", "core.help", "read", TaskRisk.LOW, false)
            else ->
                GoalStep("brain-conversation", "brain.conversation", "reply", TaskRisk.NORMAL, false)
        }
        val intent = when {
            command == "/status" || naturalStatus -> PlannedIntent.STATUS
            command == "/help" || naturalHelp -> PlannedIntent.HELP
            else -> PlannedIntent.BRAIN_CONVERSATION
        }
        return TaskPlan(intent, GoalGraph(listOf(step)))
    }

    companion object {
        const val MAX_PLAN_INPUT_CHARS = 3400
        const val MAX_DETERMINISTIC_PLAN_CHARS = 2000
    }
}
