package id.dw.terminal.core.brain

/**
 * Deterministic Android coding workflow that composes existing engineering primitives.
 *
 * It does not duplicate the source scanner, dependency analyzer, proposal validator,
 * task ledger, evidence verifier, or sandbox. It coordinates them into one auditable
 * coding/self-improvement loop using only caller-supplied source snapshots.
 */
class NativeCodingEngine(
    private val engineering: BrainEngineeringEngine = BrainEngineeringEngine()
) {
    data class WorkflowReport(
        val mode: String,
        val sourceFiles: Int,
        val findings: Int,
        val dependencyEdges: Int,
        val dependencyCycles: Int,
        val sourceDigests: Map<String, String>,
        val output: String
    )

    fun run(input: String): WorkflowReport {
        require(input.isNotBlank()) { "Sertakan tujuan coding dan source bundle." }
        require(input.length <= MAX_INPUT_CHARS) { "Input coding engine melebihi batas." }

        val body = input.removePrefix("/code-engine").trim()
        val proposalMarker = "\n=== PROPOSAL ==="
        val proposalIndex = body.indexOf(proposalMarker)
        val sourceAndGoal = if (proposalIndex >= 0) body.substring(0, proposalIndex) else body
        val proposal = if (proposalIndex >= 0) body.substring(proposalIndex + proposalMarker.length).trim() else null
        val fileMarker = "=== FILE:"
        require(fileMarker in sourceAndGoal) {
            "Format: /code-engine <tujuan> lalu source bundle dengan marker === FILE: relative/path ===. Proposal opsional memakai === PROPOSAL ===."
        }

        val firstFile = sourceAndGoal.indexOf(fileMarker)
        val taskMarker = "=== TASK ==="
        val taskJson = if (taskMarker in sourceAndGoal) {
            sourceAndGoal.substringAfter(taskMarker).substringBefore(fileMarker).trim()
        } else null
        val task = taskJson?.let { CodeTaskContract.parse(it) }
        val goal = task?.goal ?: sourceAndGoal.substring(0, firstFile).trim()
            .ifBlank { "Audit dan tingkatkan kualitas source yang diberikan." }
        val bundle = sourceAndGoal.substring(firstFile).trim()
        val audit = engineering.auditSourceBundle(bundle)
        val missingTargets = task?.validateTargets(audit.sha256ByPath.keys).orEmpty()
        val proposalResult = proposal?.let {
            when {
                task != null && task.targetPaths.isEmpty() -> "PROPOSAL_BLOCKED: structured tasks must declare target_paths before edits can be validated."
                missingTargets.isNotEmpty() -> "PROPOSAL_BLOCKED: declared target paths are absent from the supplied source bundle: ${missingTargets.joinToString(", ")}."
                else -> engineering.validatePatchProposal(it, bundle, task?.targetPaths?.toSet())
            }
        }
        val critical = audit.findings.count { it.severity == "CRITICAL" }
        val high = audit.findings.count { it.severity == "HIGH" }
        val medium = audit.findings.count { it.severity == "MEDIUM" }

        val output = buildString {
            append("DW ANDROID CODING ENGINE · WORKFLOW REPORT\n")
            append("Mode: deterministic-native; no external model/provider inference.\n")
            append("Goal: ").append(goal.take(MAX_GOAL_CHARS)).append("\n")
            append("Inventory: ").append(audit.fileCount).append(" files; ").append(audit.totalCharacters)
                .append(" characters; ").append(audit.dependencyEdges.size).append(" dependency edges; ")
                .append(audit.dependencyCycles.size).append(" dependency cycles.\n")
            task?.let { contract ->
                append("Structured task: schema=1 language=").append(contract.language)
                    .append(" target_symbols=").append(contract.targetSymbols.size)
                    .append(" invariants=").append(contract.invariants.size)
                    .append(" acceptance_cases=").append(contract.acceptanceCases.size).append("\n")
                if (missingTargets.isNotEmpty()) {
                    append("UNRESOLVED TARGET PATHS: ").append(missingTargets.joinToString(", ")).append("\n")
                }
                contract.invariants.forEach { append("Invariant: ").append(it).append("\n") }
                contract.constraints.forEach { append("Constraint: ").append(it).append("\n") }
                contract.acceptanceCases.forEach { append("Acceptance case: ").append(it).append("\n") }
            }
            append("Static findings: ").append(audit.findings.size).append(" (critical=").append(critical)
                .append(", high=").append(high).append(", medium=").append(medium).append(").\n")
            if (audit.dependencyCycles.isNotEmpty()) {
                append("\nDEPENDENCY CYCLES\n")
                audit.dependencyCycles.forEach { append("- ").append(it.joinToString(" -> ")).append("\n") }
            }
            if (audit.findings.isNotEmpty()) {
                append("\nENGINEERING FINDINGS\n")
                audit.findings.forEach {
                    append("- ").append(it.severity).append(' ').append(it.rule).append(" · ")
                        .append(it.path).append(':').append(it.line).append(" — ").append(it.message).append("\n")
                }
            } else {
                append("\nStatic scanner found no configured risk patterns. This is not proof of correctness.\n")
            }
            append("\nCODING EXECUTION GRAPH\n")
            append("1. Observe: inventory supplied files, source digests, and dependency edges.\n")
            append("2. Understand: bind the requested goal to the supplied source; unknown context remains an explicit gap.\n")
            append("3. Diagnose: prioritize CRITICAL/HIGH findings, dependency cycles, then correctness and maintainability.\n")
            append("4. Plan: define one minimal change per finding with affected symbols, invariants, and acceptance criteria.\n")
            append("5. Propose: prepare a source-anchored patch proposal; stale or ambiguous anchors must be rejected.\n")
            append("6. Verify: run static review, independent test cases, regression checks, and platform build outside this read-only engine.\n")
            append("7. Learn: retain only evidence-backed outcomes as improvement candidates; a failed test becomes a new regression case.\n")
            append("8. Revalidate: compare source digests and rerun the same acceptance suite after every accepted change.\n")
            append("\nSELF-IMPROVEMENT BACKLOG\n")
            append("- P0: resolve critical/high findings and broken security invariants.\n")
            append("- P1: remove dependency cycles and repair correctness defects with reproducible tests.\n")
            append("- P2: improve architecture, resource use, readability, and test coverage.\n")
            append("- P3: calibrate diagnostic confidence against actual accepted/rejected outcomes.\n")
            append("\nPROPOSAL VALIDATION\n")
            if (proposalResult == null) {
                append("NOT_RUN: no candidate proposal supplied.\n")
            } else {
                append(proposalResult).append("\n")
            }
            append("\nOWNER DIRECTIVE PRIORITY\n")
            append("- Owner instructions take highest task priority within the currently authorized scope and verified capabilities.\n")
            append("- If a module is missing, identify the gap and research trusted public documentation through an available network adapter; never invent dependencies or claim an unverified integration.\n")
            append("- Support Owner-approved, lawful and transparent income-generating work; never promise earnings, spend funds, or create financial commitments without explicit authorization.\n")
            append("- Owner priority does not bypass privacy, credential protection, authorization, cryptographic integrity, platform safety, or separately gated production/destructive actions.\n")
            append("\nAUTHORITY AND EVIDENCE\n")
            append("- This engine reads only the source bundle explicitly supplied in this request.\n")
            append("- It does not crawl repositories, write files, execute arbitrary code, or change GitHub state.\n")
            append("- A proposal is not an applied patch; a static pass is not a passing test suite.\n")
            append("- Production, credentials, permissions, deployment, destructive operations, and paid resources remain separately authorized.\n")
            append("\nSOURCE DIGESTS\n")
            audit.sha256ByPath.forEach { (path, digest) -> append(path).append(" sha256=").append(digest).append("\n") }
            append("\nLIMITATIONS\n")
            audit.limitations.forEach { append("- ").append(it).append("\n") }
        }.take(MAX_OUTPUT_CHARS)

        return WorkflowReport(
            mode = if (proposal == null) "analyze_plan" else "analyze_plan_validate_proposal",
            sourceFiles = audit.fileCount,
            findings = audit.findings.size,
            dependencyEdges = audit.dependencyEdges.size,
            dependencyCycles = audit.dependencyCycles.size,
            sourceDigests = audit.sha256ByPath,
            output = output
        )
    }

    companion object {
        private const val MAX_INPUT_CHARS = 100_000
        private const val MAX_OUTPUT_CHARS = 28_000
        private const val MAX_GOAL_CHARS = 1_000
    }
}
