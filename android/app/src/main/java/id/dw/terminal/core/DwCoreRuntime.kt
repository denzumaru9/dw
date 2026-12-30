package id.dw.terminal.core

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper
import id.dw.terminal.OfflineOwnerSession
import id.dw.terminal.TokenVault
import id.dw.terminal.MemoryInstallationVault
import id.dw.terminal.TerminalApi
import id.dw.terminal.DW_TERMINAL_ORIGIN
import id.dw.terminal.core.crypto.AndroidCoreCrypto
import id.dw.terminal.core.contracts.FailureKind
import id.dw.terminal.core.contracts.TaskEnvelope
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.contracts.TaskState
import id.dw.terminal.core.contracts.TaskTransitions
import id.dw.terminal.core.brain.BrainEvidence
import id.dw.terminal.core.brain.BrainJournalEvent
import id.dw.terminal.core.brain.BrainObjective
import id.dw.terminal.core.brain.BrainObjectiveEngine
import id.dw.terminal.core.brain.ObjectiveSnapshot
import id.dw.terminal.core.brain.BrainConversationEngine
import id.dw.terminal.core.brain.NativeCognitiveEngine
import id.dw.terminal.core.brain.NativeCodingEngine
import id.dw.terminal.core.brain.NativeSelfModel
import id.dw.terminal.core.brain.UnifiedBrainCapabilityCoverage
import id.dw.terminal.core.brain.LearningEvaluationEvidence
import id.dw.terminal.core.brain.LearningPromotionGate
import id.dw.terminal.core.brain.LearningPromotionState
import id.dw.terminal.core.brain.BrainControlCycle
import id.dw.terminal.core.brain.BrainRequirement
import org.json.JSONArray
import org.json.JSONObject
import id.dw.terminal.core.brain.BrainEngineeringEngine
import id.dw.terminal.core.brain.BrainReasoningEngine
import id.dw.terminal.core.brain.BrainStateReconciler
import id.dw.terminal.core.brain.BrainTextRelations
import id.dw.terminal.core.brain.BrainSnapshotCodec
import id.dw.terminal.core.brain.ObjectiveState
import id.dw.terminal.core.brain.ReconciledBrainState
import id.dw.terminal.core.execution.BoundedExecutor
import id.dw.terminal.core.memory.ConversationTurn
import id.dw.terminal.core.memory.LocalConversationMemory
import id.dw.terminal.core.operational.GitHubReadOnlyAdapter
import id.dw.terminal.core.operational.AndroidResourceMonitor
import id.dw.terminal.core.operational.AndroidResourceSnapshot
import id.dw.terminal.core.memory.KnowledgeJournalIntegrity
import id.dw.terminal.core.memory.AndroidMemorySyncOutbox
import id.dw.terminal.core.memory.MemorySyncCoordinator
import id.dw.terminal.core.memory.SyncableTaskStatus
import id.dw.terminal.core.memory.KnowledgeJournalRecord
import id.dw.terminal.core.memory.EncryptedKnowledgeBackup
import id.dw.terminal.core.workspace.OwnerWorkspaceGrantManager
import id.dw.terminal.core.planning.GoalGraph
import id.dw.terminal.core.planning.GoalStep
import id.dw.terminal.core.planning.PlannedIntent
import id.dw.terminal.core.planning.TaskPlanner
import id.dw.terminal.core.recovery.RecoveryAction
import id.dw.terminal.core.recovery.RecoveryCoordinator
import id.dw.terminal.core.policy.CapabilityRegistry
import id.dw.terminal.core.policy.PolicyGate
import id.dw.terminal.core.policy.PhoneCoreGovernance
import id.dw.terminal.core.validation.EvidenceVerifier
import id.dw.terminal.core.validation.TaskEvidence
import id.dw.terminal.core.sandbox.AlgorithmSandboxClient
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.util.UUID
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.sync.Mutex

data class OwnerKnowledgeMetadata(
    val category: String = "owner-note",
    val tags: List<String> = emptyList(),
    val provenance: String = "owner-created",
    val sourceId: String = "local-owner",
    val sourceVersion: String = "1",
    val confidence: Double = 1.0,
    val ownerScope: String = "local-owner",
    val ownerConsented: Boolean = false,
    val expiresAt: Long? = null
)

data class CoreReply(
    val taskId: String,
    val userText: String,
    val assistantText: String,
    val state: String
)

data class CoreDiagnostics(
    val ownerSessionActive: Boolean,
    val nativeRuntimeAvailable: Boolean,
    val modelLoaded: Boolean,
    val modelSha256: String?,
    val taskCount: Int,
    val checkpointCount: Int,
    val eventCount: Int,
    val knowledgeCount: Int,
    val databaseIntegrity: String,
    val brainJournalEvents: Int = 0,
    val brainUnresolvedTaskCount: Int = 0,
    val brainBlockedTaskCount: Int = 0,
    val brainAcceptedTaskCount: Int = 0,
    val brainCancelledTaskCount: Int = 0,
    val brainSnapshotCount: Int = 0,
    val brainSnapshotInvalidCount: Int = 0,
    val brainObjectiveCount: Int = 0,
    val brainAcceptedObjectiveCount: Int = 0
)

/** Phone-first Core host. Cloud inference is never used as an automatic fallback. */
class DwCoreRuntime(context: Context) : AutoCloseable {
    private val appContext = context.applicationContext
    private val ownerSession = OfflineOwnerSession(appContext)
    private val store = CoreStore(appContext)
    private val brainConversation = BrainConversationEngine()
    private val nativeCognition = NativeCognitiveEngine(brainConversation)
    private val planner = TaskPlanner(brainConversation::classifyTaskIntent)
    private val evidenceVerifier = EvidenceVerifier()
    private val recoveryCoordinator = RecoveryCoordinator()
    private val localMemory = LocalConversationMemory()
    private val brainEngineering = BrainEngineeringEngine()
    private val nativeCoding = NativeCodingEngine(brainEngineering)
    private val nativeSelfModel = NativeSelfModel()
    private val githubReadOnly = GitHubReadOnlyAdapter()
    private val brainReasoning = BrainReasoningEngine()
    private val policyGate = PolicyGate(CapabilityRegistry.phoneCoreDefaults())
    private val cancellationRequested = AtomicBoolean(false)
    @Volatile private var lifecycleEventSink: ((String) -> Unit)? = null
    private data class ActiveConversationContext(
        val input: String,
        val turns: List<BrainConversationEngine.Turn>,
        val knowledge: List<String>,
        val understanding: BrainConversationEngine.Understanding
    )
    @Volatile private var activeConversationContext: ActiveConversationContext? = null
    private val submitMutex = Mutex()
    private val submissionPrepared = AtomicBoolean(false)
    private val pendingStoreClose = AtomicBoolean(false)
    private val storeClosed = AtomicBoolean(false)
    @Volatile private var closed = false
    private val executor: BoundedExecutor = BoundedExecutor(policyGate).apply {
        bind("core.status", "read") { _, _, _ ->
            val state = diagnostics()
            "DW Core lokal aktif. Brain deterministik aktif; task=${state.taskCount}, event=${state.eventCount}, " +
                "knowledge=${state.knowledgeCount}, objective_accepted=${state.brainAcceptedObjectiveCount}. " +
                "Brain snapshot invalid=${state.brainSnapshotInvalidCount}. " +
                "LLM/provider inference: DISABLED; explicit /karang uses the bounded experimental on-device neural writer."
        }
        bind("core.help", "read") { _, _, _ ->
            "DW Core/Brain satu engine. Perintah: /status, /brain-status, /capabilities, /capability-health, /brain-cycle, /brain-analyze, /self-model, /plan, /ask-local, /karang <topik>, /remember, /recall, /summarize-and-actions, /diagnose, /structure-feedback, /code-engine, /review, /repo-audit, /architecture, /sql-review, /extract-code, /validate-patch-proposal, /knowledge-import, /algorithm-verify, /github-repo <owner/repo>, /github-file <owner/repo> <path>, /memory-enroll, /memory-devices, /memory-revoke <installation_id>, /memory-sync. UI menyediakan OCR lokal untuk gambar, PDF dan video. Coding memakai rencana dan analisis deterministik; tidak ada generasi patch atau perubahan file otomatis. Audio ASR dan eksekusi algoritma arbitrary source masih diblokir sampai tersedia adapter pemrosesan audio dan sandbox eksekusi terisolasi."
        }
        bind("memory.sync", "enroll_installation") { _, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Memory enrollment was cancelled.")
            val existing = MemoryInstallationVault.load(appContext)
            if (existing != null) {
                "Memory sync sudah terdaftar untuk instalasi ini: " + existing.installationId + ". Credential tersimpan di Android Keystore."
            } else {
                val ownerToken = TokenVault.load(appContext)
                    ?: throw IllegalStateException("Sesi Owner perlu diverifikasi ulang sebelum enrollment.")
                val credential = withContext(Dispatchers.IO) {
                    TerminalApi(DW_TERMINAL_ORIGIN, ownerToken).enrollMemoryInstallation()
                }
                MemoryInstallationVault.save(appContext, credential)
                "Enrollment memory sync berhasil. installation_id=" + credential.installationId +
                    "; credential disimpan terenkripsi di Android Keystore dan hanya dikirim sekali oleh gateway. " +
                    "Sinkronisasi data belum dijalankan sampai kontrak backup/restore lulus."
            }
        }
        bind("memory.sync", "revoke_installation") { input, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Memory revocation was cancelled.")
            val installationId = input.trim().substringAfter(" ", "").trim()
            require(installationId.matches(Regex("dw-android-[0-9a-f-]{36}"))) {
                "Gunakan /memory-revoke diikuti installation_id DW Android yang akan dicabut."
            }
            val ownerToken = TokenVault.load(appContext)
                ?: throw IllegalStateException("Sesi Owner perlu diverifikasi ulang sebelum revocation.")
            withContext(Dispatchers.IO) {
                TerminalApi(DW_TERMINAL_ORIGIN, ownerToken).revokeMemoryInstallation(installationId)
            }
            val localCredential = MemoryInstallationVault.load(appContext)
            if (localCredential?.installationId == installationId) MemoryInstallationVault.clear(appContext)
            "Credential instalasi " + installationId + " berhasil dicabut pada gateway. " +
                if (localCredential?.installationId == installationId) "Credential lokal juga dibersihkan." else "Credential lokal perangkat ini tidak berubah."
        }
        bind("memory.sync", "list_installations") { _, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Installation inventory was cancelled.")
            val ownerToken = TokenVault.load(appContext)
                ?: throw IllegalStateException("Sesi Owner perlu diverifikasi ulang sebelum inventaris perangkat.")
            val installations = withContext(Dispatchers.IO) {
                TerminalApi(DW_TERMINAL_ORIGIN, ownerToken).listMemoryInstallations()
            }
            buildString {
                append("Inventaris instalasi Owner (maksimum 8):\\n")
                installations.forEach { item ->
                    append("- ").append(item.installationId).append(" status=").append(item.status)
                        .append(" current=").append(item.isCurrent)
                        .append(" last_seen=").append(item.lastSeenAt ?: "unknown").append("\n")
                }
                append("Aktif: ").append(installations.count { it.status == "active" }).append("/8")
            }
        }
        bind("memory.sync", "sync_events") { _, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Memory synchronization was cancelled.")
            val credential = MemoryInstallationVault.load(appContext) ?: run {
                val ownerToken = TokenVault.load(appContext)
                    ?: throw IllegalStateException("Sesi Owner perlu diverifikasi ulang sebelum enrollment.")
                val created = withContext(Dispatchers.IO) { TerminalApi(DW_TERMINAL_ORIGIN, ownerToken).enrollMemoryInstallation() }
                MemoryInstallationVault.save(appContext, created)
                created
            }
            val outbox = AndroidMemorySyncOutbox(appContext)
            try {
                val report = withContext(Dispatchers.IO) {
                    MemorySyncCoordinator.runOnce(
                        TerminalApi(DW_TERMINAL_ORIGIN, credential.token, credential.installationId),
                        outbox,
                        credential.installationId,
                        store.syncableTaskStatuses()
                    )
                }
                report.render()
            } finally {
                outbox.close()
            }
        }
        bind("brain.conversation", "reply") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Conversation was cancelled.")
            val sharedContext = activeConversationContext?.takeIf { it.input == input }
            val recentTurns = sharedContext?.turns ?: store.history()
                .filter { it.state == "COMPLETED" }
                .takeLast(LocalConversationMemory.DEFAULT_MAX_TURNS)
                .map { ConversationTurn(it.userText, it.assistantText) }
                .map { BrainConversationEngine.Turn(it.userText, it.assistantText) }
            val savedKnowledge = sharedContext?.knowledge ?: runCatching {
                store.searchKnowledgeRelevant(input)
            }.getOrDefault(emptyList())
            val understanding = sharedContext?.understanding
                ?: brainConversation.understand(input, recentTurns, savedKnowledge)
            lifecycleEventSink?.invoke(
                "BRAIN_UNDERSTANDING intent=${understanding.intent.name} " +
                    "confidence_permille=${understanding.confidencePermille} " +
                    "matched_domains=${understanding.matchedDomains.size} " +
                    "request_intent=${understanding.requestIntent} " +
                    "request_reason=${understanding.requestReason} " +
                    "needs_clarification=${understanding.needsClarification}"
            )
            var internetNotice: String? = null
            val remoteSources = if (brainConversation.requiresInternet(input)) {
                val token = TokenVault.load(appContext)
                if (token == null) {
                    internetNotice = "Akses internet DW belum tersedia: sesi Owner perlu diverifikasi ulang."
                    emptyList()
                } else {
                    try {
                        withContext(Dispatchers.IO) { TerminalApi(DW_TERMINAL_ORIGIN, token).research(input) }
                            .also { if (it.isEmpty()) internetNotice = "Pencarian internet tidak menemukan sumber yang cocok." }
                    } catch (_: Exception) {
                        internetNotice = "Pencarian internet belum tersedia. DW tetap menggunakan knowledge lokal dan tidak mengarang hasil web."
                        emptyList()
                    }
                }
            } else emptyList()
            if (brainConversation.requiresInternet(input)) {
                lifecycleEventSink?.invoke("WEB_RESEARCH completed=" + remoteSources.size + " d1_cache_or_live=true")
            }
            val cognitiveResult = nativeCognition.think(
                input = input,
                recentTurns = recentTurns,
                savedKnowledge = savedKnowledge,
                availableCapabilities = policyGate.availableOfflineOperations(),
                precomputedUnderstanding = understanding,
                onStage = { stage ->
                    lifecycleEventSink?.invoke("COGNITIVE_STAGE $stage")
                    if (stage == "learning_candidate_unverified") {
                        store.recordBrainControlEvent("learning.candidate", "unverified")
                    }
                }
            )
            cognitiveResult.learningSignal?.let { candidate ->
                store.saveCognitiveLearningCandidate(UUID.randomUUID().toString(), candidate)
            }
            lifecycleEventSink?.invoke(
                "COGNITIVE_EVALUATION confidence_permille=" + cognitiveResult.evaluation.confidencePermille +
                    " grounded=" + cognitiveResult.evaluation.evidenceGrounded +
                    " calibration=" + cognitiveResult.evaluation.calibration
            )
            val answer = cognitiveResult.response ?: brainConversation.reply(
                input,
                recentTurns,
                savedKnowledge,
                policyGate.availableOfflineOperations(),
                remoteSources,
                precomputedUnderstanding = understanding,
                cancelled = isCancelled
            )
            val finalAnswer = internetNotice?.let { answer + "\n\n" + it } ?: answer
            if (isCancelled()) throw CancellationException("Conversation was cancelled.")
            onOutputDelta(finalAnswer)
            finalAnswer
        }
        bind("brain.conversation", "summarize_actions") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Summarization was cancelled.")
            val answer = brainConversation.summarizeAndActions(input)
            if (isCancelled()) throw CancellationException("Summarization was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.reasoning", "diagnose_failure") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Diagnosis was cancelled.")
            val answer = brainReasoning.diagnose(input).render()
            if (isCancelled()) throw CancellationException("Diagnosis was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.reasoning", "structure_feedback") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Feedback structuring was cancelled.")
            val answer = brainReasoning.structureFeedback(input)
            if (isCancelled()) throw CancellationException("Feedback structuring was cancelled.")
            if (answer.isBlank()) throw IllegalArgumentException("Feedback kosong.")
            onOutputDelta(answer)
            answer
        }

        bind("brain.engineering", "review_source") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Source review was cancelled.")
            val firstLine = input.lineSequence().firstOrNull().orEmpty().trim().removePrefix("/review").trim()
            val language = firstLine.takeIf { it.matches(Regex("[A-Za-z]{2,16}")) }?.lowercase() ?: "text"
            val source = if (language == "text") input.removePrefix("/review").trim() else input.substringAfter('\n', "")
            require(source.isNotBlank()) { "Gunakan /review [python|kotlin|java|javascript|typescript|sql] lalu tempel source." }
            val findings = brainEngineering.reviewSource(source, language)
            val answer = if (findings.isEmpty()) "Tidak ditemukan pola risiko statis pada source yang diberikan. Ini bukan bukti source bebas bug." else
                findings.joinToString("\n") { "${it.severity} ${it.rule} · baris ${it.line}: ${it.message}" }
            if (isCancelled()) throw CancellationException("Source review was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "audit_source_bundle") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Repository audit was cancelled.")
            val bundle = input.substringAfter('\n', "").ifBlank { input.removePrefix("/repo-audit").removePrefix("/architecture").trim() }
            val report = brainEngineering.auditSourceBundle(bundle)
            val answer = buildString {
                append("Audit source lokal · ").append(report.fileCount).append(" file · ").append(report.totalCharacters).append(" karakter\\n")
                append("Dependency edges: ").append(report.dependencyEdges.size).append("; siklus: ").append(report.dependencyCycles.size).append("\n")
                report.dependencyCycles.forEach { append("CYCLE: ").append(it.joinToString(" -> ")).append("\n") }
                if (report.findings.isEmpty()) append("Tidak ada pola risiko statis terdeteksi.\\n")
                report.findings.forEach { append(it.severity).append(' ').append(it.rule).append(" · ").append(it.path).append(':').append(it.line).append(" — ").append(it.message).append("\n") }
                append("SHA-256 per file: ").append(report.sha256ByPath.entries.joinToString { "${it.key}=${it.value}" }).append("\n")
                report.limitations.forEach { append("Batasan: ").append(it).append("\n") }
            }
            if (isCancelled()) throw CancellationException("Repository audit was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "review_sql_migration") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("SQL review was cancelled.")
            val sql = input.substringAfter('\n', "").ifBlank { input.removePrefix("/sql-review").trim() }
            require(sql.isNotBlank()) { "Sertakan SQL setelah /sql-review." }
            val report = brainEngineering.reviewPostgresMigration(sql)
            val answer = buildString {
                append("PostgreSQL migration review: ").append(report.verdict).append(" · ").append(report.findingCount).append(" temuan\\n")
                report.findings.forEach { append(it.severity).append(' ').append(it.rule).append(" · baris ").append(it.line).append(": ").append(it.message).append("\n") }
                report.limitations.forEach { append("Batasan: ").append(it).append("\n") }
            }
            if (isCancelled()) throw CancellationException("SQL review was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "extract_code") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Code extraction was cancelled.")
            val firstLine = input.lineSequence().firstOrNull().orEmpty().trim().removePrefix("/extract-code").trim()
            val language = firstLine.takeIf { it.matches(Regex("[A-Za-z0-9_+-]{1,16}")) }?.lowercase() ?: "any"
            val raw = input.substringAfter('\n', "").ifBlank {
                val inline = input.removePrefix("/extract-code").trim()
                if (language == "any") inline else inline.removePrefix(language).trim()
            }
            val blocks = brainEngineering.extractCodeBlocks(raw, language)
            val answer = if (blocks.isEmpty()) "Tidak ada code block yang cocok dengan bahasa yang diminta." else
                blocks.mapIndexed { index, code -> "Code block ${index + 1}:\\n$code" }.joinToString("\n\n")
            if (isCancelled()) throw CancellationException("Code extraction was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "validate_patch_proposal") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Patch proposal validation was cancelled.")
            val payload = input.substringAfter('\n', "")
            val separator = "=== PROPOSAL ==="
            require(separator in payload) {
                "Sertakan source bundle lalu marker === PROPOSAL === dan JSON proposal."
            }
            val sourceBundle = payload.substringBefore(separator).trim()
            val proposal = payload.substringAfter(separator).trim()
            val answer = brainEngineering.validatePatchProposal(proposal, sourceBundle)
            if (isCancelled()) throw CancellationException("Patch proposal validation was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "coding_workflow") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Coding workflow was cancelled.")
            val codingInput = if ("=== FILE:" in input) input else {
                require(input.length <= MAX_WORKSPACE_CODING_GOAL_CHARS) {
                    "Coding goal exceeds the bounded Owner-workspace mode input."
                }
                val workspaceBundle = withContext(Dispatchers.IO) { ownerWorkspaceSourceBundle() }
                input.trimEnd() + "\n" + workspaceBundle
            }
            val report = nativeCoding.run(codingInput)
            if (isCancelled()) throw CancellationException("Coding workflow was cancelled.")
            lifecycleEventSink?.invoke(
                "CODING_WORKFLOW mode=${report.mode} files=${report.sourceFiles} findings=${report.findings} " +
                    "dependency_edges=${report.dependencyEdges} cycles=${report.dependencyCycles} " +
                    "source=owner_selected_saf_workspace"
            )
            onOutputDelta(report.output)
            report.output
        }
        bind("brain.knowledge", "import_source_bundle") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Knowledge import was cancelled.")
            val bundle = input.substringAfter('\n', "")
            val chunks = brainEngineering.extractKnowledgeChunks(bundle)
            require(chunks.isNotEmpty()) { "Tidak ada konten teknis yang dapat diimpor." }
            val sourceDigest = java.security.MessageDigest.getInstance("SHA-256")
                .digest(bundle.toByteArray(Charsets.UTF_8))
                .joinToString("") { "%02x".format(it) }
            val retentionDeadline = System.currentTimeMillis() + KNOWLEDGE_RETENTION_DAYS * 24L * 60L * 60L * 1000L
            chunks.forEachIndexed { index, chunk ->
                if (isCancelled()) throw CancellationException("Knowledge import was cancelled.")
                val tags = Regex("[\\p{L}\\p{N}_-]{3,}").findAll(chunk.lowercase())
                    .map { it.value }.distinct().take(16).toList()
                store.saveTechnicalKnowledge(
                    chunk,
                    OwnerKnowledgeMetadata(
                        category = "technical",
                        tags = tags,
                        provenance = "Owner-selected Android source bundle; imported text snapshot only",
                        sourceId = "bundle-sha256:$sourceDigest",
                        sourceVersion = "phone-core-1",
                        confidence = 0.85,
                        ownerScope = "local-owner",
                        ownerConsented = true,
                        expiresAt = retentionDeadline
                    )
                )
                lifecycleEventSink?.invoke("BRAIN_KNOWLEDGE_IMPORTED chunk=${index + 1} total=${chunks.size}")
            }
            val answer = "Knowledge lokal terenkripsi berhasil ditambahkan: ${chunks.size} potongan dari bundle source. Brain akan memakai catatan ini melalui retrieval CoreStore."
            onOutputDelta(answer)
            answer
        }
        bind("brain.engineering", "verify_algorithm_sandbox") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Algorithm verification was cancelled.")
            val header = input.lineSequence().firstOrNull().orEmpty()
                .removePrefix("/algorithm-verify").trim()
            val functionName = header.removePrefix("function:").trim()
            val payload = input.substringAfter('\n', "")
            val candidateMarker = "=== CANDIDATE ==="
            val casesMarker = "=== CASES ==="
            require(functionName.isNotBlank() && candidateMarker in payload && casesMarker in payload &&
                payload.indexOf(casesMarker) > payload.indexOf(candidateMarker)) {
                "Format: /algorithm-verify function:<name> then === CANDIDATE === source and === CASES === JSON test cases."
            }
            val source = payload.substringAfter(candidateMarker).substringBefore(casesMarker).trim()
            val casesJson = payload.substringAfter(casesMarker).trim()
            val answer = withContext(Dispatchers.IO) {
                AlgorithmSandboxClient(appContext).verify(source, functionName, casesJson)
            }
            if (isCancelled()) throw CancellationException("Algorithm verification was cancelled.")
            onOutputDelta(answer)
            val sandboxStatus = JSONObject(answer).optString("status")
            if (sandboxStatus == "BLOCKED") {
                throw IllegalStateException("Algorithm sandbox blocked: ${JSONObject(answer).optString("reason", "resource_guard")}")
            }
            answer
        }
        bind("brain.engineering", "verify_algorithm_readiness") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Algorithm verification request was cancelled.")
            val payload = input.substringAfter('\n', "")
            val candidate = payload.substringAfter("candidate:", "").substringBefore("oracle:").trim()
            val oracle = payload.substringAfter("oracle:", "").substringBefore("cases:").trim()
            val cases = payload.substringAfter("cases:", "").trim().toIntOrNull() ?: 0
            val answer = brainEngineering.algorithmVerificationReadiness(candidate, oracle, cases)
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "deterministic_plan") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Brain planning was cancelled.")
            val answer = planner.buildDeterministicPlan(input)
            if (isCancelled()) throw CancellationException("Brain planning was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "self_model_report") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Self-model inspection was cancelled.")
            val state = diagnostics()
            val report = nativeSelfModel.inspect(
                descriptors = policyGate.capabilityDescriptors(),
                handlerHealth = executor.healthReport(),
                ownerSessionActive = state.ownerSessionActive,
                databaseIntegrity = state.databaseIntegrity,
                knowledgeJournalIntegrity = store.verifyKnowledgeJournal().substringAfter("status=").substringBefore(" "),
                unresolvedTasks = state.brainUnresolvedTaskCount,
                blockedTasks = state.brainBlockedTaskCount,
                invalidSnapshots = state.brainSnapshotInvalidCount,
                keystoreReady = store.isEncryptionKeyAvailable()
            )
            val answer = report.render() + "\n" +
                "Safe-bootstrap: policy_available; " +
                "repository_workspace=NOT_CONFIGURED; exact_path_grants=NONE; automatic_file_mutation=DISABLED. " +
                "The Android policy validator is fail-closed and requires an explicit existing workspace and Owner-scoped grants."
            if (isCancelled()) throw CancellationException("Self-model inspection was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "observe") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Brain observation was cancelled.")
            val state = diagnostics()
            val answer = "Brain/Core observation\n" +
                "tasks=${state.taskCount}; events=${state.eventCount}; checkpoints=${state.checkpointCount}; " +
                "knowledge=${state.knowledgeCount}; objectives=${state.brainObjectiveCount}; " +
                "accepted_objectives=${state.brainAcceptedObjectiveCount}; invalid_snapshots=${state.brainSnapshotInvalidCount}; " +
                "blocked_tasks=${state.brainBlockedTaskCount}; unresolved_tasks=${state.brainUnresolvedTaskCount}.\n" +
                "Database integrity: ${state.databaseIntegrity}. Generative model path: disabled."
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "capability_inventory") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Capability inventory was cancelled.")
            val answer = policyGate.availableOfflineOperations().joinToString("\n")
            onOutputDelta(answer)
            answer
        }
        bind("brain.governance", "audit_policy") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Governance audit was cancelled.")
            val answer = PhoneCoreGovernance.auditPolicy().joinToString("\n") { descriptor ->
                "${descriptor.name} v${descriptor.version} offline=${descriptor.availableOffline} " +
                    "max_risk=${descriptor.maximumRisk.name.lowercase()} operations=${descriptor.operations.sorted().joinToString(",")}"
            }
            onOutputDelta(answer)
            answer
        }
        bind("brain.governance", "authorize_operation") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Authorization query was cancelled.")
            val payload = input.removePrefix("/authorize-check").trim()
            require(payload.length in 2..4_000) { "Sertakan JSON operasi yang akan diperiksa." }
            val request = JSONObject(payload)
            val capability = request.getString("capability")
            val operation = request.getString("operation")
            val risk = TaskRisk.valueOf(request.optString("risk", "normal").uppercase())
            require(capability.matches(Regex("[a-z][a-z0-9_.-]{1,63}")))
            require(operation.matches(Regex("[a-z][a-z0-9_.-]{0,63}")))
            val decision = PhoneCoreGovernance.authorizeOperation(
                capability = capability,
                operation = operation,
                risk = risk,
                offline = request.optBoolean("offline", true),
                estimatedCostMicros = request.optLong("estimated_cost_micros", 0L),
                approvalReference = request.optString("approval_reference").takeIf { it.isNotBlank() }
            )
            val answer = JSONObject()
                .put("allowed", decision.allowed)
                .put("reason", decision.reason)
                .put("capability", capability)
                .put("operation", operation)
                .put("risk", risk.name.lowercase())
                .put("execution_started", false)
                .toString()
            onOutputDelta(answer)
            answer
        }
        bind("brain.learning", "list_candidates") { _, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Learning status was cancelled.")
            store.learningLifecycleSummary()
        }
        bind("brain.learning", "approve_candidate") { input, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Learning approval was cancelled.")
            val candidateId = input.trim().substringAfter(" ", "").trim()
            require(candidateId.matches(Regex("[A-Za-z0-9_.:-]{1,96}"))) {
                "Gunakan /learning-approve diikuti candidate_id."
            }
            store.recordLearningReview(candidateId, evidence = null, ownerApproved = true).name
        }
        bind("brain.learning", "rollback_candidate") { input, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Learning rollback was cancelled.")
            val candidateId = input.trim().substringAfter(" ", "").trim()
            require(candidateId.matches(Regex("[A-Za-z0-9_.:-]{1,96}"))) {
                "Gunakan /learning-rollback diikuti candidate_id."
            }
            store.recordLearningReview(candidateId, evidence = null, ownerApproved = false, rollbackRequested = true).name
        }
        bind("brain.coordinator", "resource_report") { _, isCancelled, _ ->
            if (isCancelled()) throw CancellationException("Resource measurement was cancelled.")
            val snapshot = AndroidResourceMonitor(appContext).capture()
            store.recordResourceSnapshot(snapshot)
            snapshot.render() + "\nHistory: up to 1000 metadata-only samples stored locally."
        }
        bind("brain.coordinator", "health_report") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Capability health report was cancelled.")
            val coverage = UnifiedBrainCapabilityCoverage.audit(policyGate.capabilityDescriptors())
            val mapped = coverage.count { it.state == id.dw.terminal.core.brain.PythonParityState.MAPPED }
            val partial = coverage.count { it.state == id.dw.terminal.core.brain.PythonParityState.PARTIAL }
            val missing = coverage.filter { it.state != id.dw.terminal.core.brain.PythonParityState.MAPPED || it.missingCapability != null || it.missingOperations.isNotEmpty() }
            val answer = buildString {
                append(executor.healthReport()).append("\n\nUNIFIED BRAIN PARITY AUDIT\n")
                append("contracts=").append(coverage.size)
                    .append(" mapped=").append(mapped)
                    .append(" partial=").append(partial)
                    .append(" missing_or_unavailable=").append(missing.size).append('\n')
                append("duplicate_operation_ownership=")
                    .append(UnifiedBrainCapabilityCoverage.validateNoDuplicateOperationOwnership()).append('\n')
                missing.forEach { finding ->
                    append("- ").append(finding.module)
                    finding.missingCapability?.let { append(" missing_capability=").append(it) }
                    if (finding.missingOperations.isNotEmpty()) append(" missing_operations=")
                        .append(finding.missingOperations.sorted().joinToString(","))
                    append(" state=").append(finding.state.name.lowercase())
                    append(" gap=").append(finding.gap.take(240)).append('\n')
                }
                append("Parity states are explicit; PARTIAL/PLATFORM_SPECIFIC/UNAVAILABLE are not counted as complete.")
            }
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "run_control_cycle") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Brain control cycle was cancelled.")
            val observed = store.diagnostics(evidenceVerifier)
            val globalObjectives = store.globalBrainObjectiveSnapshot(evidenceVerifier)
            val globalBrain = BrainObjectiveEngine(evidenceVerifier = { true }).apply {
                restore(globalObjectives)
            }
            val cycle = BrainControlCycle(
                objectives = globalBrain,
                authorizeObjective = { objective ->
                    val risk = runCatching { TaskRisk.valueOf(objective.risk.uppercase()) }.getOrNull()
                    risk != null && policyGate.authorize(
                        taskId = "brain-global-objective",
                        capability = "brain.coordinator",
                        operation = "run_control_cycle",
                        risk = risk,
                        offline = true
                    ).allowed
                },
                appendJournal = { kind, facts ->
                    store.recordBrainControlEvent(kind, facts["action"] ?: facts["status"] ?: "observed")
                    lifecycleEventSink?.invoke("BRAIN_CONTROL_EVENT kind=$kind")
                }
            ).runCycle(
                taskCount = observed.taskCount,
                reconciled = observed.brainState,
                capabilityHealth = executor.healthReport().lines().take(64)
            )
            val answer = "DW Brain global control cycle\n" +
                "status=${cycle.observation.status.wireValue}; action=${cycle.decision.action.wireValue}; " +
                "objective=${cycle.decision.objectiveId ?: "none"}; execution_started=${cycle.executionStarted}.\n" +
                "reason=${cycle.decision.reason}\n" +
                "unresolved=${cycle.observation.unresolvedTasks.size}; blocked=${cycle.observation.blockedTasks.size}; " +
                "accepted=${cycle.observation.acceptedTasks.size}; objectives=${cycle.observation.objectiveCount}; " +
                "ready_objectives=${cycle.observation.readyObjectiveCount}; accepted_objectives=${cycle.observation.acceptedObjectiveCount}; " +
                "blocked_objectives=${cycle.observation.blockedObjectiveCount}; capability_lines=${cycle.observation.capabilityHealth.size}.\n" +
                "This control tick observes, reconciles, decides and journals; it never launches task execution."
            onOutputDelta(answer)
            answer
        }
        bind("brain.coordinator", "analyze_problem") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Structured Brain analysis was cancelled.")
            val payload = input.substringAfter('\n', "")
            require(payload.isNotBlank()) {
                "Format: /brain-analyze lalu JSON object berisi requirements dan completed."
            }
            val root = JSONObject(payload)
            val requirementArray = root.optJSONArray("requirements")
                ?: throw IllegalArgumentException("requirements must be a JSON array.")
            require(requirementArray.length() <= BrainControlCycle.MAX_REQUIREMENTS) {
                "Problem requirement count exceeds the Brain bound."
            }
            fun strings(array: JSONArray?): List<String> {
                if (array == null) return emptyList()
                require(array.length() <= BrainControlCycle.MAX_REQUIREMENTS)
                return (0 until array.length()).map { index ->
                    array.optString(index).also { require(it.isNotBlank()) }
                }
            }
            val declared = (0 until requirementArray.length()).map { index ->
                val item = requirementArray.optJSONObject(index)
                    ?: throw IllegalArgumentException("Each requirement must be a JSON object.")
                BrainRequirement(
                    id = item.getString("id"),
                    title = item.getString("title"),
                    dependsOn = strings(item.optJSONArray("depends_on")).toSet(),
                    conflictsWith = strings(item.optJSONArray("conflicts_with")).toSet(),
                    acceptance = strings(item.optJSONArray("acceptance")),
                    risk = item.optString("risk", "normal")
                )
            }
            val statementArray = root.optJSONArray("statements")
            require(!root.has("statements") || statementArray != null) { "statements must be a JSON array." }
            val extraction = BrainTextRelations.extract(
                declared.associate { it.id to it.title },
                (0 until (statementArray?.length() ?: 0)).map { statementArray!!.getString(it) }
            )
            val requirements = declared.map { item ->
                item.copy(
                    dependsOn = item.dependsOn + extraction.relations
                        .filter { it.kind == "depends" && it.left == item.id }.map { it.right },
                    conflictsWith = item.conflictsWith + extraction.relations
                        .filter { it.kind == "conflicts" && (it.left == item.id || it.right == item.id) }
                        .map { if (it.left == item.id) it.right else it.left }
                )
            }
            val completed = strings(root.optJSONArray("completed")).toSet()
            val analysis = BrainControlCycle(BrainObjectiveEngine(), { true }) { _, _ -> }
                .analyzeRequirements(requirements, completed)
            val missing = JSONObject()
            analysis.missingDependencies.forEach { (id, values) -> missing.put(id, JSONArray(values)) }
            val conflicts = JSONArray()
            analysis.conflicts.forEach { pair -> conflicts.put(JSONArray().put(pair.first).put(pair.second)) }
            val cycles = JSONArray()
            analysis.dependencyCycles.forEach { cycle -> cycles.put(JSONArray(cycle)) }
            val answer = JSONObject()
                .put("schema", 1)
                .put("ready", analysis.ready)
                .put("ordered_task_ids", JSONArray(analysis.orderedIds))
                .put("missing_dependencies", missing)
                .put("conflicts", conflicts)
                .put("dependency_cycles", cycles)
                .put("blocked_by_dependencies", JSONArray(analysis.blockedByDependencies))
                .put("execution_started", false)
                .put("parsed_statements", JSONArray(extraction.parsed))
                .put("unparsed_statements", JSONArray(extraction.unparsed))
                .toString()
            if (isCancelled()) throw CancellationException("Structured Brain analysis was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("github.readonly", "inspect_public_repo") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("GitHub repository inspection was cancelled.")
            val repository = input.removePrefix("/github-repo").trim()
            require(repository.isNotBlank()) { "Format: /github-repo owner/repo." }
            val answer = withContext(Dispatchers.IO) { githubReadOnly.inspectPublicRepository(repository) }
            if (isCancelled()) throw CancellationException("GitHub repository inspection was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("github.readonly", "read_public_file") { input, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("GitHub file read was cancelled.")
            val payload = input.removePrefix("/github-file").trim()
            val repository = payload.substringBefore(' ')
            val path = payload.substringAfter(' ', "").trim()
            require(repository.isNotBlank() && path.isNotBlank()) { "Format: /github-file owner/repo path/to/file." }
            val answer = withContext(Dispatchers.IO) { githubReadOnly.readPublicFile(repository, path) }
            if (isCancelled()) throw CancellationException("GitHub file read was cancelled.")
            onOutputDelta(answer)
            answer
        }
        bind("memory.local", "append") { input, _, _ ->
            store.saveKnowledge(input)
            "Catatan tersimpan terenkripsi di memori lokal DW."
        }
        bind("memory.local", "search") { input, _, _ ->
            val matches = store.searchKnowledge(input)
            if (matches.isEmpty()) "Tidak ada catatan lokal yang cocok."
            else matches.joinToString("\n\n")
        }
        bind("memory.local", "verify_journal") { _, isCancelled, onOutputDelta ->
            if (isCancelled()) throw CancellationException("Knowledge journal verification was cancelled.")
            val answer = store.verifyKnowledgeJournal()
            if (isCancelled()) throw CancellationException("Knowledge journal verification was cancelled.")
            onOutputDelta(answer)
            answer
        }
            }

    init {
        try {
            ownerSession.requireAuthenticated()
            store.markInterruptedTasks(recoveryCoordinator)
        } catch (error: Exception) {
            runCatching { store.close() }
            throw error
        }
    }

    /** External LLM providers are disabled; Core/Brain remains the sole task execution path. */
    val isModelLoaded: Boolean get() = false

    fun prepareSubmission() {
        check(!closed) { "DW Core runtime is closed." }
        check(submitMutex.tryLock()) { "DW Core sedang memproses tugas lain; tunggu hingga selesai." }
        if (!submissionPrepared.compareAndSet(false, true)) {
            submitMutex.unlock()
            closeStoreIfPending()
            throw IllegalStateException("DW Core sudah memiliki permintaan yang disiapkan.")
        }
        cancellationRequested.set(false)
    }

    fun abortPreparedSubmission() {
        if (submissionPrepared.compareAndSet(true, false)) {
            submitMutex.unlock()
            closeStoreIfPending()
        }
    }

    fun cancelGeneration() {
        if (!closed) {
            cancellationRequested.set(true)
        }
    }

    suspend fun submit(
        text: String,
        onOutputDelta: (String) -> Unit = {}
    ): CoreReply = submit(text, onOutputDelta, {})

    suspend fun submit(
        text: String,
        onOutputDelta: (String) -> Unit,
        onLifecycleEvent: (String) -> Unit
    ): CoreReply {
        val prepared = submissionPrepared.compareAndSet(true, false)
        if (!prepared) {
            check(submitMutex.tryLock()) { "DW Core sedang memproses tugas lain; tunggu hingga selesai." }
            cancellationRequested.set(false)
        }
        lifecycleEventSink = onLifecycleEvent
        activeConversationContext = null
        return try {
            submitExclusive(text, onOutputDelta)
        } finally {
            activeConversationContext = null
            submissionPrepared.set(false)
            submitMutex.unlock()
            lifecycleEventSink = null
            closeStoreIfPending()
        }
    }

    private fun closeStoreIfPending() {
        if (pendingStoreClose.compareAndSet(true, false) && storeClosed.compareAndSet(false, true)) {
            store.close()
        }
    }

    private suspend fun submitExclusive(text: String, onOutputDelta: (String) -> Unit): CoreReply {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        val normalized = text.trim()
        require(normalized.isNotEmpty()) { "Pesan tidak boleh kosong." }
        val inputLimit = when {
            normalized.startsWith("/repo-audit") || normalized.startsWith("/architecture") -> MAX_SOURCE_AUDIT_INPUT_CHARS
            normalized.startsWith("/algorithm-verify") -> MAX_SANDBOX_INPUT_CHARS
            normalized.startsWith("/brain-analyze") -> MAX_PROBLEM_INPUT_CHARS
            normalized.startsWith("/extract-code") || normalized.startsWith("/knowledge-import") || normalized.startsWith("/validate-patch-proposal") || normalized.startsWith("/code-engine") -> MAX_SOURCE_AUDIT_INPUT_CHARS
            normalized.startsWith("/github-repo") || normalized.startsWith("/github-file") -> MAX_GITHUB_INPUT_CHARS
            normalized.startsWith("/review") || normalized.startsWith("/sql-review") -> MAX_ENGINEERING_INPUT_CHARS
            else -> MAX_INPUT_CHARS
        }
        require(normalized.length <= inputLimit) { "Pesan terlalu panjang untuk jenis permintaan ini." }
        val conversationContext = store.history()
            .filter { it.state == "COMPLETED" }
            .takeLast(LocalConversationMemory.DEFAULT_MAX_TURNS)
            .map { BrainConversationEngine.Turn(it.userText, it.assistantText) }
        val localKnowledge = runCatching {
            store.searchKnowledgeRelevant(normalized)
        }.getOrDefault(emptyList())
        val understandingInput = normalized.removePrefix("/ask-local").trim().ifBlank { normalized }
        val sharedUnderstanding = brainConversation.understand(
            understandingInput,
            conversationContext,
            localKnowledge
        )
        activeConversationContext = ActiveConversationContext(
            input = understandingInput,
            turns = conversationContext,
            knowledge = localKnowledge,
            understanding = sharedUnderstanding
        )
        lifecycleEventSink?.invoke(
            "BRAIN_UNDERSTANDING intent=${sharedUnderstanding.intent.name} " +
                "confidence_permille=${sharedUnderstanding.confidencePermille} " +
                "matched_domains=${sharedUnderstanding.matchedDomains.size} " +
                "request_intent=${sharedUnderstanding.requestIntent} " +
                "request_reason=${sharedUnderstanding.requestReason} " +
                "needs_clarification=${sharedUnderstanding.needsClarification}"
        )
        lifecycleEventSink?.invoke("PLANNER_START")
        val plannerStartedAt = System.nanoTime()
        val plan = planner.plan(normalized, sharedUnderstanding)
        lifecycleEventSink?.invoke("PLANNER_COMPLETE duration_ms=${(System.nanoTime() - plannerStartedAt) / 1_000_000L}")
        val id = UUID.randomUUID().toString()
        val approvalRequired = plan.risk == TaskRisk.HIGH || plan.risk == TaskRisk.CRITICAL
        store.register(id, normalized, plan.risk, approvalRequired)
        lifecycleEventSink?.invoke("TASK_CREATED id=$id")
        if (plan.intent == PlannedIntent.SUMMARIZE_AND_ACTIONS &&
            normalized.drop("/summarize-and-actions".length).trim().isEmpty()
        ) {
            val message = "Sertakan teks sumber setelah /summarize-and-actions agar DW tidak mengarang ringkasan."
            store.needsInput(id, "summary_source_required", message)
            return CoreReply(id, normalized, message, "NEEDS_INPUT")
        }
        val commandPayload = when (plan.intent) {
            PlannedIntent.SUMMARIZE_AND_ACTIONS -> normalized.drop("/summarize-and-actions".length).trim()
            PlannedIntent.DIAGNOSE_FAILURE -> normalized.drop("/diagnose".length).trim()
            PlannedIntent.STRUCTURE_FEEDBACK -> normalized.drop("/structure-feedback".length).trim()
            PlannedIntent.MEMORY_SAVE, PlannedIntent.MEMORY_SEARCH -> normalized.substringAfter(" ", "").trim()
            PlannedIntent.BRAIN_PLAN -> if (normalized.startsWith("/plan")) normalized.removePrefix("/plan").trim() else normalized
            PlannedIntent.BRAIN_CONVERSATION -> if (normalized.startsWith("/ask-local")) normalized.removePrefix("/ask-local").trim() else normalized
            else -> normalized
        }
        val missingCommandInput = when {
            plan.intent == PlannedIntent.MEMORY_SAVE && commandPayload.isBlank() ->
                "Sertakan catatan setelah /remember agar DW tahu apa yang harus disimpan."
            plan.intent == PlannedIntent.MEMORY_SEARCH && commandPayload.isBlank() ->
                "Sertakan kata kunci setelah /recall agar pencarian catatan tetap terarah."
            plan.intent == PlannedIntent.DIAGNOSE_FAILURE && commandPayload.isBlank() ->
                "Sertakan log atau pesan kegagalan setelah /diagnose."
            plan.intent == PlannedIntent.STRUCTURE_FEEDBACK && commandPayload.isBlank() ->
                "Sertakan log setelah /structure-feedback."
            plan.intent == PlannedIntent.SOURCE_REVIEW && commandPayload.substringAfter("\n", "").isBlank() ->
                "Gunakan /review [bahasa] lalu tempel source yang ingin diperiksa."
            plan.intent == PlannedIntent.REPOSITORY_AUDIT && !commandPayload.contains("=== FILE:") ->
                "Pilih file source untuk audit atau sertakan bundle dengan format === FILE: relative/path ===."
            plan.intent == PlannedIntent.ARCHITECTURE_ANALYSIS && !commandPayload.contains("=== FILE:") ->
                "Pilih file source untuk analisis arsitektur atau sertakan bundle dengan format === FILE: relative/path ===."
            plan.intent == PlannedIntent.SQL_MIGRATION_REVIEW && commandPayload.removePrefix("/sql-review").trim().isBlank() ->
                "Gunakan /sql-review lalu tempel SQL migration."
            plan.intent == PlannedIntent.CODE_EXTRACTION && !commandPayload.contains("```") ->
                "Gunakan /extract-code [bahasa] lalu tempel teks yang berisi code fence."
            plan.intent == PlannedIntent.PATCH_PROPOSAL_VALIDATION &&
                (!commandPayload.contains("=== FILE:") || !commandPayload.contains("=== PROPOSAL ===")) ->
                "Sertakan source bundle dan proposal JSON terpisah dengan marker === PROPOSAL ===."
            plan.intent == PlannedIntent.KNOWLEDGE_IMPORT && !commandPayload.contains("=== FILE:") ->
                "Pilih source lalu gunakan Jadikan knowledge lokal, atau sertakan bundle file dengan format === FILE: relative/path ===."
            plan.intent == PlannedIntent.ALGORITHM_VERIFICATION && commandPayload.substringAfter("\n", "").isBlank() ->
                "Sertakan kandidat, oracle independen, dan kasus uji setelah /algorithm-verify."
            plan.intent == PlannedIntent.BRAIN_PLAN && normalized.startsWith("/plan") && commandPayload.isBlank() ->
                "Sertakan tujuan setelah /plan."
            plan.intent == PlannedIntent.BRAIN_CONVERSATION && normalized.startsWith("/ask-local") && commandPayload.isBlank() ->
                "Sertakan pertanyaan setelah /ask-local."
            else -> null
        }
        if (missingCommandInput != null) {
            val reason = when (plan.intent) {
                PlannedIntent.MEMORY_SAVE -> "memory_note_required"
                PlannedIntent.MEMORY_SEARCH -> "memory_query_required"
                PlannedIntent.DIAGNOSE_FAILURE -> "diagnosis_evidence_required"
                PlannedIntent.STRUCTURE_FEEDBACK -> "feedback_required"
                else -> "command_input_required"
            }
            store.needsInput(id, reason, missingCommandInput)
            return CoreReply(id, normalized, missingCommandInput, "NEEDS_INPUT")
        }

        // Clarification is a task-lifecycle outcome, not a normal completed answer.
        // Reuse the existing Brain understanding, encrypted history and task ledger.
        if (plan.intent == PlannedIntent.BRAIN_CONVERSATION) {
            val parsedUnderstanding = if (commandPayload == understandingInput) sharedUnderstanding
                else brainConversation.understand(commandPayload, conversationContext, localKnowledge)
            val understanding = if (nativeCognition.isOwnerCorrection(commandPayload)) {
                parsedUnderstanding.copy(needsClarification = false)
            } else parsedUnderstanding
            if (understanding.needsClarification) {
                lifecycleEventSink?.invoke(
                    "BRAIN_NEEDS_INPUT intent=${understanding.intent.name} reason=${understanding.requestReason}"
                )
                val message = brainConversation.reply(
                    commandPayload,
                    conversationContext,
                    localKnowledge,
                    policyGate.availableOfflineOperations(),
                    precomputedUnderstanding = understanding
                )
                store.needsInput(id, "brain_clarification_required", message)
                return CoreReply(id, normalized, message, "NEEDS_INPUT")
            }
        }

        var taskStarted = false
        var activeStep: GoalStep? = null
        var activeStepIndex = -1
        var activeInputHash: String? = null
        var activeInputPayload: String? = null
        var brainEngine: BrainObjectiveEngine? = null
        try {
            store.start(id)
            taskStarted = true
            lifecycleEventSink?.invoke("TASK_STARTED id=$id")
            // Every request now uses deterministic Core/Brain handlers.
            // No model planning, GGUF loading, JNI call, or generative fallback exists here.
            val executionPlan = plan
            val verifiedEvidence = mutableMapOf<String, TaskEvidence>()

            val objectiveDefinitions = buildList {
                executionPlan.goalGraph.steps.forEachIndexed { index, step ->
                    add(
                        BrainObjective(
                            id = step.stepId,
                            title = "Sub-tugas ${index + 1}",
                            description = step.instructionPrefix.take(300),
                            acceptance = listOf("output_verified"),
                            dependsOn = step.dependsOnStepIds,
                            risk = step.risk.name.lowercase(),
                            taskIds = listOf(id)
                        )
                    )
                }
            }
            val brain = BrainObjectiveEngine(
                objectives = objectiveDefinitions,
                evidenceVerifier = { fact ->
                    val trusted = verifiedEvidence[fact.sha256]
                    trusted != null &&
                        fact.verifier == "dw.task-evidence.v1" &&
                        fact.source == "${trusted.capability}:${trusted.operation}" &&
                        evidenceVerifier.verify(trusted, id)
                }
            )
            brainEngine = brain
            store.saveBrainSnapshot(id, brain.snapshot())
            var stepInput = commandPayload
            var finalOutput: String? = null
            executionPlan.goalGraph.steps.forEachIndexed { index, step ->
                ensureNotCancelled()
                brain.activate(step.stepId)
                val persistedStepIndex = index
                val effectiveStepInput = step.instructionPrefix + stepInput
                val inputEvidence = evidenceVerifier.create(id, step.stepId, "input", effectiveStepInput)
                activeStep = step
                activeStepIndex = persistedStepIndex
                activeInputHash = inputEvidence.sha256
                activeInputPayload = effectiveStepInput
                store.checkpoint(
                    taskId = id,
                    stepId = step.stepId,
                    stepIndex = persistedStepIndex,
                    state = "RUNNING",
                    inputSha256 = inputEvidence.sha256,
                    outputSha256 = null,
                    inputPayload = effectiveStepInput
                )
                store.saveBrainSnapshot(id, brain.snapshot())
                val result = executor.execute(
                    taskId = id,
                    capability = step.capability,
                    operation = step.operation,
                    input = effectiveStepInput,
                    risk = step.risk,
                    offline = step.capability !in setOf("github.readonly", "memory.sync"),
                    cancellationRequested = { cancellationRequested.get() },
                    onOutputDelta = if (index == executionPlan.goalGraph.steps.lastIndex) onOutputDelta else { _: String -> Unit }
                )
                if (!result.completed) throw IllegalStateException(result.reason)
                ensureNotCancelled()
                val stepOutput = requireNotNull(result.output) { "Executor returned no output." }
                val outputEvidence = evidenceVerifier.create(id, step.capability, step.operation, stepOutput)
                check(evidenceVerifier.verify(outputEvidence, id)) { "Step evidence verification failed." }
                verifiedEvidence[outputEvidence.sha256] = outputEvidence
                store.checkpoint(
                    taskId = id,
                    stepId = step.stepId,
                    stepIndex = persistedStepIndex,
                    state = "COMPLETED",
                    inputSha256 = inputEvidence.sha256,
                    outputSha256 = outputEvidence.sha256,
                    inputPayload = effectiveStepInput,
                    outputPayload = stepOutput
                )
                brain.accept(
                    step.stepId,
                    listOf(
                        BrainEvidence(
                            criterion = "output_verified",
                            source = "${step.capability}:${step.operation}",
                            sha256 = outputEvidence.sha256,
                            verifier = "dw.task-evidence.v1"
                        )
                    )
                )
                store.saveBrainSnapshot(id, brain.snapshot())
                activeStep = null
                activeStepIndex = -1
                activeInputHash = null
                activeInputPayload = null
                stepInput = stepOutput
                finalOutput = stepOutput
            }
            ensureNotCancelled()
            val output = requireNotNull(finalOutput) { "Goal graph produced no output." }
            require(output.isNotBlank()) { "DW Core/Brain handler returned an empty response." }
            check(brain.snapshot().records.all { it.state == ObjectiveState.ACCEPTED }) {
                "Brain objective graph did not reach a fully verified terminal state."
            }
            val evidence = evidenceVerifier.create(id, "goal_graph", executionPlan.intent.name, output)
            check(evidenceVerifier.verify(evidence, id)) { "Evidence verification failed." }
            ensureNotCancelled()
            store.complete(id, output, "sha256:" + evidence.sha256)
            lifecycleEventSink?.invoke("TASK_COMPLETED id=$id")
            return CoreReply(id, normalized, output, "COMPLETED")
        } catch (cancelled: CancellationException) {
            // Coroutine cancellation must not strand a started ledger task in RUNNING.
            // If the runtime itself is closing, its store may already be closing too.
            if (closed) throw cancelled
            val message = if (cancellationRequested.get()) {
                "Tugas dihentikan oleh Owner."
            } else {
                "Eksekusi coroutine terhenti; task ditutup sebagai CANCELLED agar tidak tertinggal RUNNING."
            }
            if (taskStarted) {
                brainEngine?.let { engine -> runCatching { store.saveBrainSnapshot(id, engine.snapshot()) } }
                activeStep?.let { step ->
                    runCatching {
                        store.checkpoint(id, step.stepId, activeStepIndex, "CANCELLED", activeInputHash.orEmpty(), null, inputPayload = activeInputPayload)
                    }
                }
            }
            runCatching { store.cancel(id, message) }
            lifecycleEventSink?.invoke("TASK_CANCELLED id=$id")
            return CoreReply(id, normalized, message, "CANCELLED")
        } catch (error: Exception) {
            if (!closed && taskStarted) {
                brainEngine?.let { engine -> runCatching { store.saveBrainSnapshot(id, engine.snapshot()) } }
                activeStep?.let { step ->
                    runCatching {
                        store.checkpoint(id, step.stepId, activeStepIndex, "FAILED", activeInputHash.orEmpty(), null, inputPayload = activeInputPayload)
                    }
                }
                val timedOut = error.message?.contains("melewati batas waktu", ignoreCase = true) == true
                val failureCode = if (timedOut) "core_operation_timeout" else "runtime_exception"
                val safeFailure = if (timedOut) {
                    "Operasi DW Core/Brain melewati batas waktu dan dihentikan dengan aman; tidak ada model atau fallback jaringan."
                } else {
                    "Tugas gagal dengan aman: ${error::class.java.simpleName}."
                }
                store.fail(id, failureCode, safeFailure)
                lifecycleEventSink?.invoke(
                    "TASK_FAILED id=$id type=${error::class.java.simpleName} code=$failureCode"
                )
            } else if (!closed) {
                runCatching { store.needsInput(id, "runtime_exception", "Tugas belum dapat dimulai; periksa status Core lalu kirim ulang.") }
            }
            return CoreReply(
                id,
                normalized,
                if (error.message?.contains("melewati batas 1200 detik", ignoreCase = true) == true) {
                    "Operasi DW Core/Brain terlalu lama dan dihentikan dengan aman; tidak ada model atau fallback jaringan."
                } else {
                    "Tugas gagal dengan aman: ${error::class.java.simpleName}. Tidak ada fallback jaringan yang dijalankan."
                },
                "FAILED"
            )
        }
    }

    /**
     * Build a bounded source snapshot from the authenticated Owner-selected SAF tree.
     * No write or patch is performed; unreadable, oversized, or non-UTF-8 files fail closed.
     */
    private fun ownerWorkspaceSourceBundle(): String {
        val ownerToken = TokenVault.load(appContext)
            ?: throw IllegalStateException("Owner session is unavailable for workspace access.")
        val manager = OwnerWorkspaceGrantManager(appContext, ownerToken)
        val entries = manager.listRepositoryFiles(maxFiles = MAX_WORKSPACE_SOURCE_FILES, maxDepth = 8)
        require(entries.isNotEmpty()) { "Owner repository workspace contains no supported source files." }
        val bundle = StringBuilder()
        var totalBytes = 0
        entries.forEach { entry ->
            val bytes = manager.readRepositoryFile(entry.relativePath, MAX_WORKSPACE_SOURCE_FILE_BYTES)
            totalBytes += bytes.size
            require(totalBytes <= MAX_WORKSPACE_SOURCE_BUNDLE_BYTES) {
                "Owner workspace source bundle exceeds its total byte bound."
            }
            val source = String(bytes, Charsets.UTF_8)
            require(source.toByteArray(Charsets.UTF_8).contentEquals(bytes)) {
                "Workspace source is not valid UTF-8: ${entry.relativePath}"
            }
            require(source.length <= MAX_WORKSPACE_SOURCE_FILE_CHARS) {
                "Workspace source file exceeds its character bound: ${entry.relativePath}"
            }
            require("=== FILE:" !in source) {
                "Workspace source contains a reserved bundle marker."
            }
            bundle.append("=== FILE: ").append(entry.relativePath).append(" ===\n")
                .append(source).append("\n")
            require(bundle.length <= MAX_WORKSPACE_SOURCE_BUNDLE_CHARS) {
                "Owner workspace source bundle exceeds its character bound."
            }
        }
        return bundle.toString()
    }

    private fun ensureNotCancelled() {
        if (cancellationRequested.get()) throw CancellationException("Task cancellation was requested by Owner.")
    }

    @Synchronized
    fun diagnostics(): CoreDiagnostics {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        val storeState = store.diagnostics(evidenceVerifier)
        return CoreDiagnostics(
            ownerSessionActive = true,
            nativeRuntimeAvailable = false,
            modelLoaded = false,
            modelSha256 = null,
            taskCount = storeState.taskCount,
            checkpointCount = storeState.checkpointCount,
            eventCount = storeState.eventCount,
            knowledgeCount = storeState.knowledgeCount,
            databaseIntegrity = storeState.databaseIntegrity,
            brainJournalEvents = storeState.brainState.memoryEvents,
            brainUnresolvedTaskCount = storeState.brainState.unresolvedTasks.size,
            brainBlockedTaskCount = storeState.brainState.blockedTasks.size,
            brainAcceptedTaskCount = storeState.brainState.acceptedTasks.size,
            brainCancelledTaskCount = storeState.brainState.cancelledTasks.size,
            brainSnapshotCount = storeState.brainSnapshotCount,
            brainSnapshotInvalidCount = storeState.brainSnapshotInvalidCount,
            brainObjectiveCount = storeState.brainObjectiveCount,
            brainAcceptedObjectiveCount = storeState.brainAcceptedObjectiveCount
        )
    }

    @Synchronized
    internal fun recordLearningEvaluation(candidateId: String, evidence: LearningEvaluationEvidence): LearningPromotionState {
        check(!closed)
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("brain.learning", "evaluate_candidate")
        return store.recordLearningReview(candidateId, evidence, ownerApproved = false)
    }

    @Synchronized
    fun approveLearningCandidate(candidateId: String): LearningPromotionState {
        check(!closed)
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("brain.learning", "approve_candidate")
        return store.recordLearningReview(candidateId, evidence = null, ownerApproved = true)
    }

    @Synchronized
    fun rollbackLearningCandidate(candidateId: String): LearningPromotionState {
        check(!closed)
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("brain.learning", "rollback_candidate")
        return store.recordLearningReview(candidateId, evidence = null, ownerApproved = false, rollbackRequested = true)
    }

    @Synchronized
    fun learningLifecycleStatus(): String {
        check(!closed)
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("brain.learning", "list_candidates")
        return store.learningLifecycleSummary()
    }

    /** Returns sanitized, durable task lifecycle events; user message content is never included. */
    @Synchronized
    fun exportKnowledgeBackup(passphrase: CharArray): String {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("memory.backup", "export_encrypted")
        return EncryptedKnowledgeBackup.encrypt(store.exportKnowledgeSnapshot("local-owner"), passphrase)
    }

    @Synchronized
    fun restoreKnowledgeBackup(envelopeJson: String, passphrase: CharArray): String {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("memory.backup", "restore_encrypted")
        val snapshot = EncryptedKnowledgeBackup.decrypt(envelopeJson, passphrase)
        return store.restoreKnowledgeSnapshot(snapshot, "local-owner")
    }

    @Synchronized
    fun knowledgeQuarantineSummary(): List<String> {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("memory.backup", "list_quarantine")
        return store.pendingKnowledgeQuarantineSummary()
    }

    @Synchronized
    fun recordTerminalActivity(direction: String, eventType: String, messageId: String) {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("diagnostics.client", "record_conversation_activity", TaskRisk.LOW)
        store.recordTerminalActivity(direction, eventType, messageId)
    }

    @Synchronized
    fun recordClientBug(area: String, exceptionType: String) {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("diagnostics.client", "record_bug", TaskRisk.LOW)
        store.recordClientBug(area, exceptionType)
    }

    @Synchronized
    fun activityLog(): List<String> {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        PhoneCoreGovernance.requireAllowed("diagnostics.client", "read_activity_log", TaskRisk.LOW)
        return store.activityLog()
    }

    @Synchronized
    fun history(): List<CoreReply> {
        check(!closed) { "DW Core runtime is closed." }
        ownerSession.requireAuthenticated()
        return store.history()
    }

    @Synchronized
    override fun close() {
        if (closed) return
        closed = true
        cancellationRequested.set(true)
        if (submissionPrepared.compareAndSet(true, false)) submitMutex.unlock()
        pendingStoreClose.set(true)
        if (submitMutex.tryLock()) {
            try {
                closeStoreIfPending()
            } finally {
                submitMutex.unlock()
            }
        }
    }

    companion object {
        private const val MAX_INPUT_CHARS = 3400
        private const val MAX_SOURCE_AUDIT_INPUT_CHARS = 100_000
        private const val MAX_WORKSPACE_CODING_GOAL_CHARS = 8_000
        private const val MAX_WORKSPACE_SOURCE_FILES = 64
        private const val MAX_WORKSPACE_SOURCE_FILE_BYTES = 64 * 1024
        private const val MAX_WORKSPACE_SOURCE_BUNDLE_BYTES = 512 * 1024
        private const val MAX_WORKSPACE_SOURCE_FILE_CHARS = 32_000
        private const val MAX_WORKSPACE_SOURCE_BUNDLE_CHARS = 90_000
        private const val MAX_GITHUB_INPUT_CHARS = 1200
        private const val KNOWLEDGE_RETENTION_DAYS = 365
        private const val MAX_ENGINEERING_INPUT_CHARS = 25_000
        private const val MAX_SANDBOX_INPUT_CHARS = 32_000
        private const val MAX_PROBLEM_INPUT_CHARS = 25_000
    }
}

private data class BrainSnapshotValidation(
    val snapshotCount: Int,
    val invalidCount: Int,
    val objectiveCount: Int,
    val acceptedObjectiveCount: Int
)

private data class CoreStoreDiagnostics(
    val taskCount: Int,
    val checkpointCount: Int,
    val eventCount: Int,
    val knowledgeCount: Int,
    val databaseIntegrity: String,
    val brainState: ReconciledBrainState,
    val brainSnapshotCount: Int,
    val brainSnapshotInvalidCount: Int,
    val brainObjectiveCount: Int,
    val brainAcceptedObjectiveCount: Int
)

/**
 * SQLite task ledger with idempotency, compare-and-set lifecycle transitions,
 * and Android Keystore-backed AES-GCM encryption for user/assistant content.
 */
private class CoreStore(context: Context) : SQLiteOpenHelper(context, "dw_core.db", null, DATABASE_VERSION) {
    private val crypto = AndroidCoreCrypto(context)

    override fun onConfigure(db: SQLiteDatabase) {
        super.onConfigure(db)
        // PRAGMA secure_delete returns its effective value on Android SQLite.
        // execSQL rejects result-producing statements; consume it through rawQuery.
        db.rawQuery("PRAGMA secure_delete=ON", null).use { cursor ->
            check(cursor.moveToFirst() && cursor.getInt(0) == 1) {
                "SQLite secure_delete could not be enabled."
            }
        }
    }

    override fun onCreate(db: SQLiteDatabase) = createSchema(db)

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {
        db.beginTransaction()
        try {
            if (oldVersion < 3) {
                val hasCoreTasks = db.rawQuery(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='core_tasks'",
                    null
                ).use { it.moveToFirst() }
                if (hasCoreTasks) {
                    db.execSQL("DROP INDEX IF EXISTS idx_core_tasks_state_updated")
                    db.execSQL("ALTER TABLE core_tasks RENAME TO core_tasks_legacy")
                    createSchema(db)
                    db.execSQL(
                        "INSERT INTO core_tasks(task_id,idempotency_key,user_text,assistant_text,risk," +
                            "approval_required,state,attempts,max_attempts,last_error_kind,evidence_ref,created_at,updated_at) " +
                            "SELECT task_id,task_id,user_text,assistant_text,'normal',0," +
                            "CASE WHEN state='NEEDS_MODEL' THEN 'NEEDS_INPUT' ELSE state END," +
                            "0,2,NULL,NULL,created_at,created_at FROM core_tasks_legacy"
                    )
                    db.execSQL("DROP TABLE core_tasks_legacy")
                } else {
                    createSchema(db)
                }
            } else if (oldVersion < 4) {
                createCheckpointSchema(db)
            }
            if (oldVersion < 5) encryptExistingRows(db)
            if (oldVersion < 6) createKnowledgeSchema(db)
            if (oldVersion < 7) ensureCheckpointPayloadColumns(db)
            if (oldVersion < 9) createEventSchema(db)
            if (oldVersion < 10) createBrainSnapshotSchema(db)
            if (oldVersion < 11) ensureKnowledgeMetadataSchema(db)
            if (oldVersion < 12) createLearningCandidateSchema(db)
            if (oldVersion < 13) createKnowledgeJournalSchema(db)
            if (oldVersion < 14) createResourceMetricSchema(db)
            if (oldVersion < 15) createLearningReviewSchema(db)
            if (oldVersion < 16) createClientDiagnosticsSchema(db)
            if (oldVersion < 17) createKnowledgeQuarantineSchema(db)
            if (oldVersion < 18) createTerminalActivitySchema(db)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    private fun createSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE core_tasks (" +
                "task_id TEXT PRIMARY KEY NOT NULL," +
                "idempotency_key TEXT NOT NULL UNIQUE," +
                "user_text TEXT NOT NULL," +
                "assistant_text TEXT NOT NULL DEFAULT ''," +
                "risk TEXT NOT NULL CHECK(risk IN ('low','normal','high','critical'))," +
                "approval_required INTEGER NOT NULL CHECK(approval_required IN (0,1))," +
                "state TEXT NOT NULL CHECK(state IN ('QUEUED','NEEDS_INPUT','RUNNING','FAILED','BLOCKED','COMPLETED','CANCELLED'))," +
                "attempts INTEGER NOT NULL CHECK(attempts BETWEEN 0 AND 3)," +
                "max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 3)," +
                "last_error_kind TEXT," +
                "evidence_ref TEXT," +
                "created_at INTEGER NOT NULL," +
                "updated_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX idx_core_tasks_state_updated ON core_tasks(state,updated_at)")
        createCheckpointSchema(db)
        createKnowledgeSchema(db)
        createEventSchema(db)
        createBrainSnapshotSchema(db)
        createLearningCandidateSchema(db)
        createKnowledgeJournalSchema(db)
        createResourceMetricSchema(db)
        createLearningReviewSchema(db)
        createClientDiagnosticsSchema(db)
        createKnowledgeQuarantineSchema(db)
        createTerminalActivitySchema(db)
    }

    private fun createTerminalActivitySchema(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE IF NOT EXISTS core_terminal_activity (
            activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
            direction TEXT NOT NULL CHECK(direction IN ('owner_to_dw','dw_to_owner')),
            event_type TEXT NOT NULL CHECK(event_type IN ('message_sent','message_received')),
            message_id TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_terminal_activity_created ON core_terminal_activity(created_at DESC)")
    }

    private fun createKnowledgeQuarantineSchema(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE IF NOT EXISTS core_knowledge_quarantine (
            quarantine_id TEXT PRIMARY KEY NOT NULL,
            entry_id TEXT NOT NULL,
            local_digest TEXT,
            remote_digest TEXT NOT NULL,
            payload_enc TEXT NOT NULL,
            created_at INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','resolved','rejected'))
        )""")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_knowledge_quarantine_status ON core_knowledge_quarantine(status,created_at DESC)")
    }

    private fun createClientDiagnosticsSchema(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE IF NOT EXISTS core_client_diagnostics (
            diagnostic_id INTEGER PRIMARY KEY AUTOINCREMENT,
            area TEXT NOT NULL,
            exception_type TEXT NOT NULL,
            created_at INTEGER NOT NULL
        )""")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_client_diagnostics_created ON core_client_diagnostics(created_at DESC)")
    }

    private fun createLearningReviewSchema(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE IF NOT EXISTS core_learning_reviews (
            review_id TEXT PRIMARY KEY NOT NULL,
            candidate_id TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('evaluated','approved','rejected','rolled_back')),
            dataset_manifest_sha256 TEXT NOT NULL,
            baseline_score_permille INTEGER NOT NULL,
            candidate_score_permille INTEGER NOT NULL,
            held_out_samples INTEGER NOT NULL,
            regression_count INTEGER NOT NULL,
            evidence_sha256 TEXT NOT NULL,
            evaluator_version TEXT NOT NULL,
            owner_approved INTEGER NOT NULL CHECK(owner_approved IN (0,1)),
            created_at INTEGER NOT NULL,
            rollback_of TEXT
        )""")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_learning_reviews_candidate ON core_learning_reviews(candidate_id,created_at DESC)")
        db.execSQL("CREATE TRIGGER IF NOT EXISTS core_learning_reviews_no_update BEFORE UPDATE ON core_learning_reviews BEGIN SELECT RAISE(ABORT,'learning reviews are append-only'); END")
        db.execSQL("CREATE TRIGGER IF NOT EXISTS core_learning_reviews_no_delete BEFORE DELETE ON core_learning_reviews BEGIN SELECT RAISE(ABORT,'learning reviews are append-only'); END")
    }

    private fun createResourceMetricSchema(db: SQLiteDatabase) {
        db.execSQL("CREATE TABLE IF NOT EXISTS core_resource_metrics (metric_id INTEGER PRIMARY KEY AUTOINCREMENT, captured_at INTEGER NOT NULL, app_heap_used_bytes INTEGER NOT NULL, app_heap_max_bytes INTEGER NOT NULL, app_pss_kb INTEGER NOT NULL, available_device_memory_bytes INTEGER NOT NULL, total_device_memory_bytes INTEGER NOT NULL, low_memory INTEGER NOT NULL CHECK(low_memory IN (0,1)), thermal_status INTEGER NOT NULL, process_cpu_time_ms INTEGER NOT NULL)")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_resource_metrics_captured ON core_resource_metrics(captured_at DESC)")
    }

    private fun createKnowledgeJournalSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_knowledge_journal (" +
                "sequence INTEGER PRIMARY KEY NOT NULL," +
                "entry_id TEXT NOT NULL," +
                "event_type TEXT NOT NULL CHECK(event_type IN ('knowledge_added','knowledge_expired','learning_candidate'))," +
                "source_id TEXT NOT NULL," +
                "content_sha256 TEXT NOT NULL," +
                "previous_hash TEXT NOT NULL," +
                "event_hash TEXT NOT NULL UNIQUE," +
                "created_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE TRIGGER IF NOT EXISTS core_knowledge_journal_no_update BEFORE UPDATE ON core_knowledge_journal BEGIN SELECT RAISE(ABORT,'knowledge journal is append-only'); END")
        db.execSQL("CREATE TRIGGER IF NOT EXISTS core_knowledge_journal_no_delete BEFORE DELETE ON core_knowledge_journal BEGIN SELECT RAISE(ABORT,'knowledge journal is append-only'); END")
        backfillKnowledgeJournal(db)
    }

    /** Existing pre-journal knowledge rows receive verifiable genesis-chain events during migration. */
    private fun backfillKnowledgeJournal(db: SQLiteDatabase) {
        val hasKnowledge = db.rawQuery(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='core_knowledge'",
            null
        ).use { it.moveToFirst() }
        if (!hasKnowledge) return
        val missing = mutableListOf<Triple<String, String, String>>()
        db.rawQuery(
            "SELECT k.entry_id, k.source_id, k.content_sha256 FROM core_knowledge k " +
                "LEFT JOIN core_knowledge_journal j ON j.entry_id=k.entry_id AND j.event_type='knowledge_added' " +
                "WHERE j.entry_id IS NULL ORDER BY k.created_at ASC",
            null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getString(0)
                val source = cursor.getString(1)
                val digest = cursor.getString(2)
                if (id.isNotBlank() && source.isNotBlank() && digest.matches(Regex("[0-9a-f]{64}"))) {
                    missing += Triple(id, source, digest)
                }
            }
        }
        missing.forEach { (id, source, digest) ->
            recordKnowledgeJournalEvent(db, id, source, digest)
        }
    }

    private fun createLearningCandidateSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_learning_candidates (" +
                "candidate_id TEXT PRIMARY KEY NOT NULL," +
                "content_enc TEXT NOT NULL," +
                "status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','accepted','rejected'))," +
                "created_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_learning_candidates_status ON core_learning_candidates(status,created_at DESC)")
    }

    private fun createBrainSnapshotSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_brain_snapshots (" +
                "task_id TEXT PRIMARY KEY NOT NULL," +
                "snapshot TEXT NOT NULL," +
                "updated_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_brain_snapshots_updated ON core_brain_snapshots(updated_at DESC)")
    }

    private fun createEventSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_task_events (" +
                "event_id INTEGER PRIMARY KEY AUTOINCREMENT," +
                "task_id TEXT NOT NULL," +
                "event_type TEXT NOT NULL CHECK(event_type IN ('lifecycle','checkpoint'))," +
                "from_state TEXT," +
                "to_state TEXT," +
                "reason_code TEXT NOT NULL CHECK(length(reason_code) BETWEEN 1 AND 80)," +
                "evidence_sha256 TEXT CHECK(evidence_sha256 IS NULL OR length(evidence_sha256)=64)," +
                "created_at INTEGER NOT NULL)"
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_task_events_task_id ON core_task_events(task_id,event_id)")
        db.execSQL(
            "CREATE TRIGGER IF NOT EXISTS core_task_events_no_update " +
                "BEFORE UPDATE ON core_task_events BEGIN " +
                "SELECT RAISE(ABORT,'task event journal is append-only'); END"
        )
        db.execSQL(
            "CREATE TRIGGER IF NOT EXISTS core_task_events_no_delete " +
                "BEFORE DELETE ON core_task_events BEGIN " +
                "SELECT RAISE(ABORT,'task event journal is append-only'); END"
        )
    }

    private fun recordEvent(
        db: SQLiteDatabase,
        taskId: String,
        eventType: String,
        fromState: String?,
        toState: String?,
        reasonCode: String,
        evidenceSha256: String? = null
    ) {
        require(eventType in setOf("lifecycle", "checkpoint"))
        require(reasonCode.length in 1..80)
        require(evidenceSha256 == null || evidenceSha256.matches(Regex("[0-9a-f]{64}")))
        val values = ContentValues().apply {
            put("task_id", taskId)
            put("event_type", eventType)
            if (fromState == null) putNull("from_state") else put("from_state", fromState)
            if (toState == null) putNull("to_state") else put("to_state", toState)
            put("reason_code", reasonCode)
            if (evidenceSha256 == null) putNull("evidence_sha256") else put("evidence_sha256", evidenceSha256)
            put("created_at", System.currentTimeMillis())
        }
        db.insertOrThrow("core_task_events", null, values)
    }

    private fun recordKnowledgeJournalEvent(db: SQLiteDatabase, entryId: String, sourceId: String, contentDigest: String) {
        val previous = db.rawQuery(
            "SELECT sequence,event_hash FROM core_knowledge_journal ORDER BY sequence DESC LIMIT 1", null
        ).use { cursor ->
            if (cursor.moveToFirst()) cursor.getLong(0) to cursor.getString(1)
            else 0L to KnowledgeJournalIntegrity.GENESIS
        }
        val sequence = previous.first + 1
        val now = System.currentTimeMillis()
        val eventHash = KnowledgeJournalIntegrity.digest(
            sequence, entryId, "knowledge_added", sourceId, contentDigest, previous.second, now
        )
        val values = ContentValues().apply {
            put("sequence", sequence)
            put("entry_id", entryId)
            put("event_type", "knowledge_added")
            put("source_id", sourceId)
            put("content_sha256", contentDigest)
            put("previous_hash", previous.second)
            put("event_hash", eventHash)
            put("created_at", now)
        }
        db.insertOrThrow("core_knowledge_journal", null, values)
    }

    fun recordResourceSnapshot(snapshot: AndroidResourceSnapshot) {
        val values = ContentValues().apply {
            put("captured_at", snapshot.capturedAt)
            put("app_heap_used_bytes", snapshot.appHeapUsedBytes)
            put("app_heap_max_bytes", snapshot.appHeapMaxBytes)
            put("app_pss_kb", snapshot.appPssKb)
            put("available_device_memory_bytes", snapshot.availableDeviceMemoryBytes)
            put("total_device_memory_bytes", snapshot.totalDeviceMemoryBytes)
            put("low_memory", if (snapshot.lowMemory) 1 else 0)
            put("thermal_status", snapshot.thermalStatus)
            put("process_cpu_time_ms", snapshot.processCpuTimeMs)
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertOrThrow("core_resource_metrics", null, values)
            db.execSQL("DELETE FROM core_resource_metrics WHERE metric_id NOT IN (SELECT metric_id FROM core_resource_metrics ORDER BY captured_at DESC,metric_id DESC LIMIT 1000)")
            db.setTransactionSuccessful()
        } finally { db.endTransaction() }
    }

    fun syncableTaskStatuses(): List<SyncableTaskStatus> {
        val result = mutableListOf<SyncableTaskStatus>()
        readableDatabase.query(
            "core_tasks", arrayOf("task_id", "state", "updated_at"),
            null, null, null, null, "updated_at ASC", "500"
        ).use { cursor ->
            while (cursor.moveToNext()) {
                result += SyncableTaskStatus(cursor.getString(0), cursor.getString(1), cursor.getLong(2))
            }
        }
        return result
    }
    fun verifyKnowledgeJournal(): String {
        val records = mutableListOf<KnowledgeJournalRecord>()
        readableDatabase.query(
            "core_knowledge_journal",
            arrayOf("sequence", "entry_id", "event_type", "source_id", "content_sha256", "previous_hash", "event_hash", "created_at"),
            null, null, null, null, "sequence ASC", (KnowledgeJournalIntegrity.MAX_RECORDS + 1).toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                if (records.size >= KnowledgeJournalIntegrity.MAX_RECORDS) {
                    return "status=FAILED reason=journal_limit_exceeded"
                }
                records += KnowledgeJournalRecord(
                    cursor.getLong(0), cursor.getString(1), cursor.getString(2), cursor.getString(3),
                    cursor.getString(4), cursor.getString(5), cursor.getString(6), cursor.getLong(7)
                )
            }
        }
        val valid = KnowledgeJournalIntegrity.verify(records)
        val status = if (valid) "PASS" else "FAILED"
        val head = records.lastOrNull()?.eventHash ?: KnowledgeJournalIntegrity.GENESIS
        return "status=$status records=${records.size} head=$head"
    }

    private fun createKnowledgeSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_knowledge (" +
                "entry_id TEXT PRIMARY KEY NOT NULL," +
                "content TEXT NOT NULL," +
                "created_at INTEGER NOT NULL," +
                "category TEXT NOT NULL DEFAULT 'owner-note'," +
                "tags_json TEXT NOT NULL DEFAULT '[]'," +
                "provenance TEXT NOT NULL DEFAULT 'owner-created'," +
                "content_sha256 TEXT NOT NULL DEFAULT ''," +
                "expires_at INTEGER," +
                "source_id TEXT NOT NULL DEFAULT 'local-owner'," +
                "source_version TEXT NOT NULL DEFAULT '1'," +
                "confidence REAL NOT NULL DEFAULT 0.5 CHECK(confidence BETWEEN 0 AND 1)," +
                "owner_scope TEXT NOT NULL DEFAULT 'local-owner'," +
                "owner_consented INTEGER NOT NULL DEFAULT 1 CHECK(owner_consented IN (0,1))," +
                "metadata_enc TEXT NOT NULL DEFAULT '')"
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_knowledge_created ON core_knowledge(created_at DESC)")
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_knowledge_scope_expiry ON core_knowledge(owner_scope,owner_consented,expires_at)")
    }

    /** Adds Python KnowledgeStore metadata and encrypts provenance without exposing content in SQLite. */
    private fun ensureKnowledgeMetadataSchema(db: SQLiteDatabase) {
        val columns = db.rawQuery("PRAGMA table_info(core_knowledge)", null).use { cursor ->
            buildSet { while (cursor.moveToNext()) add(cursor.getString(1)) }
        }
        val declarations = listOf(
            "category" to "TEXT NOT NULL DEFAULT 'owner-note'",
            "tags_json" to "TEXT NOT NULL DEFAULT '[]'",
            "provenance" to "TEXT NOT NULL DEFAULT 'owner-created'",
            "content_sha256" to "TEXT NOT NULL DEFAULT ''",
            "expires_at" to "INTEGER",
            "source_id" to "TEXT NOT NULL DEFAULT 'local-owner'",
            "source_version" to "TEXT NOT NULL DEFAULT '1'",
            "confidence" to "REAL NOT NULL DEFAULT 0.5",
            "owner_scope" to "TEXT NOT NULL DEFAULT 'local-owner'",
            "owner_consented" to "INTEGER NOT NULL DEFAULT 1",
            "metadata_enc" to "TEXT NOT NULL DEFAULT ''"
        )
        declarations.filter { it.first !in columns }.forEach { (name, declaration) ->
            db.execSQL("ALTER TABLE core_knowledge ADD COLUMN $name $declaration")
        }
        val rows = mutableListOf<Pair<String, String>>()
        db.query("core_knowledge", arrayOf("entry_id", "content"), null, null, null, null, null).use { cursor ->
            while (cursor.moveToNext()) rows += cursor.getString(0) to cursor.getString(1)
        }
        rows.forEach { (id, storedContent) ->
            // Accept only known authenticated ciphertext or a legacy plaintext row
            // from the pre-v11 schema; re-seal legacy text before committing metadata.
            val plaintext = if (storedContent.startsWith("dwcore:v1:")) {
                crypto.decrypt(storedContent, knowledgeAad(id))
            } else {
                storedContent
            }
            require(plaintext.isNotEmpty() && plaintext.length <= MAX_KNOWLEDGE_CHARS) {
                "Legacy knowledge content is invalid; migration stopped."
            }
            val encryptedContent = if (storedContent.startsWith("dwcore:v1:")) {
                storedContent
            } else {
                crypto.encrypt(plaintext, knowledgeAad(id))
            }
            val digest = sha256(plaintext)
            val metadata = JSONObject().put("category", "owner-note").put("tags", JSONArray())
                .put("provenance", "legacy owner-created note").put("source_id", "local-owner")
                .put("source_version", "1").put("confidence", 1.0)
            val values = ContentValues().apply {
                put("content", encryptedContent)
                put("content_sha256", digest)
                put("metadata_enc", crypto.encrypt(metadata.toString(), knowledgeMetadataAad(id)))
            }
            check(db.update("core_knowledge", values, "entry_id=?", arrayOf(id)) == 1) {
                "Knowledge metadata migration lost a row."
            }
        }
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_knowledge_scope_expiry ON core_knowledge(owner_scope,owner_consented,expires_at)")
    }

    private fun sha256(value: String): String =
        java.security.MessageDigest.getInstance("SHA-256")
            .digest(value.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it) }

    private fun createCheckpointSchema(db: SQLiteDatabase) {
        db.execSQL(
            "CREATE TABLE IF NOT EXISTS core_checkpoints (" +
                "task_id TEXT NOT NULL," +
                "step_id TEXT NOT NULL," +
                "step_index INTEGER NOT NULL CHECK(step_index BETWEEN 0 AND 7)," +
                "state TEXT NOT NULL CHECK(state IN ('RUNNING','COMPLETED','FAILED','BLOCKED','CANCELLED'))," +
                "input_sha256 TEXT NOT NULL," +
                "output_sha256 TEXT," +
                "input_payload TEXT," +
                "output_payload TEXT," +
                "updated_at INTEGER NOT NULL," +
                "PRIMARY KEY(task_id,step_id))"
        )
        db.execSQL("CREATE INDEX IF NOT EXISTS idx_core_checkpoints_task_state ON core_checkpoints(task_id,state)")
    }

    fun register(id: String, input: String, risk: TaskRisk, approvalRequired: Boolean) {
        val now = System.currentTimeMillis()
        val values = ContentValues().apply {
            put("task_id", id)
            put("idempotency_key", id)
            put("user_text", crypto.encrypt(input, userTextAad(id)))
            put("assistant_text", crypto.encrypt("", assistantTextAad(id)))
            put("risk", risk.wireValue)
            put("approval_required", if (approvalRequired) 1 else 0)
            put("state", "QUEUED")
            put("attempts", 0)
            put("max_attempts", 2)
            put("created_at", now)
            put("updated_at", now)
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            val existing = db.query(
                "core_tasks", arrayOf("task_id"), "idempotency_key=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            if (existing == null) {
                db.insertOrThrow("core_tasks", null, values)
                recordEvent(db, id, "lifecycle", null, "QUEUED", "task_registered")
            }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun checkpoint(
        taskId: String,
        stepId: String,
        stepIndex: Int,
        state: String,
        inputSha256: String,
        outputSha256: String?,
        inputPayload: String?,
        outputPayload: String? = null
    ) {
        require(stepIndex in 0 until GoalGraph.MAX_GOAL_STEPS)
        require(state in setOf("RUNNING", "COMPLETED", "FAILED", "BLOCKED", "CANCELLED"))
        require(inputSha256.matches(Regex("[0-9a-f]{64}")))
        require(outputSha256 == null || outputSha256.matches(Regex("[0-9a-f]{64}")))
        require(inputPayload != null && inputPayload.length <= MAX_CHECKPOINT_PAYLOAD_CHARS)
        require(outputPayload == null || outputPayload.length <= MAX_CHECKPOINT_PAYLOAD_CHARS)
        val values = ContentValues().apply {
            put("task_id", taskId)
            put("step_id", stepId)
            put("step_index", stepIndex)
            put("state", state)
            put("input_sha256", inputSha256)
            if (outputSha256 == null) putNull("output_sha256") else put("output_sha256", outputSha256)
            put("input_payload", crypto.encrypt(inputPayload, checkpointAad(taskId, stepId, "input")))
            if (outputPayload == null) putNull("output_payload")
            else put("output_payload", crypto.encrypt(outputPayload, checkpointAad(taskId, stepId, "output")))
            put("updated_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            val checkpointRow = db.insertWithOnConflict(
                "core_checkpoints", null, values, SQLiteDatabase.CONFLICT_REPLACE
            )
            check(checkpointRow != -1L) { "Checkpoint persistence failed." }
            recordEvent(db, taskId, "checkpoint", null, state, "step_${state.lowercase()}")
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    private fun ensureCheckpointPayloadColumns(db: SQLiteDatabase) {
        val columns = mutableSetOf<String>()
        db.rawQuery("PRAGMA table_info(core_checkpoints)", null).use { cursor ->
            val nameIndex = cursor.getColumnIndex("name")
            while (cursor.moveToNext()) if (nameIndex >= 0) columns += cursor.getString(nameIndex)
        }
        if ("input_payload" !in columns) {
            db.execSQL("ALTER TABLE core_checkpoints ADD COLUMN input_payload TEXT")
        }
        if ("output_payload" !in columns) {
            db.execSQL("ALTER TABLE core_checkpoints ADD COLUMN output_payload TEXT")
        }
    }

    private fun checkpointAad(taskId: String, stepId: String, field: String) =
        "core_checkpoints:$taskId:$stepId:$field:v1"

    fun start(id: String) =
        transition(id, setOf("QUEUED"), "RUNNING", incrementAttempt = true)

    fun complete(id: String, assistantText: String, evidence: String) =
        transition(
            id, setOf("RUNNING"), "COMPLETED",
            assistantText = assistantText, evidenceRef = evidence
        )

    fun needsInput(id: String, error: String, assistantText: String) =
        transition(
            id, setOf("QUEUED"), "NEEDS_INPUT",
            assistantText = assistantText, errorKind = error
        )

    fun fail(id: String, error: String, assistantText: String) =
        transition(
            id, setOf("RUNNING"), "FAILED",
            assistantText = assistantText, errorKind = error
        )

    fun cancel(id: String, assistantText: String) =
        transition(
            id, setOf("QUEUED", "RUNNING"), "CANCELLED",
            assistantText = assistantText, errorKind = "cancelled"
        )

    private fun transition(
        id: String,
        expected: Set<String>,
        next: String,
        assistantText: String? = null,
        evidenceRef: String? = null,
        errorKind: String? = null,
        incrementAttempt: Boolean = false
    ) {
        val db = writableDatabase
        db.beginTransaction()
        try {
            val currentState = db.query(
                "core_tasks", arrayOf("state"), "task_id=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            check(currentState in expected) { "Illegal or missing task lifecycle transition." }
            val from = TaskState.valueOf(requireNotNull(currentState))
            val to = TaskState.valueOf(next)
            TaskTransitions.requireAllowed(from, to)

            val assignments = when {
                incrementAttempt -> "state=?,attempts=attempts+1,last_error_kind=NULL,updated_at=?"
                next == "COMPLETED" -> "state=?,assistant_text=?,evidence_ref=?,last_error_kind=NULL,updated_at=?"
                else -> "state=?,assistant_text=?,last_error_kind=?,updated_at=?"
            }
            val args = mutableListOf<Any>(next)
            when {
                incrementAttempt -> Unit
                next == "COMPLETED" -> {
                    args += crypto.encrypt(assistantText.orEmpty(), assistantTextAad(id))
                    args += evidenceRef.orEmpty()
                }
                else -> {
                    args += crypto.encrypt(assistantText.orEmpty(), assistantTextAad(id))
                    args += errorKind.orEmpty()
                }
            }
            args += System.currentTimeMillis()
            args += id
            args.addAll(expected)
            val placeholders = expected.joinToString(",") { "?" }
            db.execSQL(
                "UPDATE core_tasks SET $assignments WHERE task_id=? AND state IN ($placeholders)",
                args.toTypedArray()
            )
            val changedRows = db.rawQuery("SELECT changes()", null).use { cursor ->
                if (cursor.moveToFirst()) cursor.getInt(0) else 0
            }
            check(changedRows == 1) { "Task lifecycle compare-and-set did not update exactly one row." }
            val state = db.query(
                "core_tasks", arrayOf("state"), "task_id=?",
                arrayOf(id), null, null, null, "1"
            ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
            check(state == next) { "Illegal or missing task lifecycle transition." }
            val reasonCode = errorKind ?: when (next) {
                "RUNNING" -> "task_started"
                "COMPLETED" -> "task_completed"
                else -> "task_state_changed"
            }
            val evidenceDigest = evidenceRef?.removePrefix("sha256:")
            recordEvent(db, id, "lifecycle", currentState, next, reasonCode, evidenceDigest)
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun markInterruptedTasks(recovery: RecoveryCoordinator) {
        val queuedIds = mutableListOf<String>()
        readableDatabase.query(
            "core_tasks", arrayOf("task_id"), "state=?", arrayOf("QUEUED"),
            null, null, null
        ).use { cursor -> while (cursor.moveToNext()) queuedIds += cursor.getString(0) }
        queuedIds.forEach { taskId ->
            val queuedValues = ContentValues().apply {
                put("state", "NEEDS_INPUT")
                put("last_error_kind", FailureKind.WORKER_INTERRUPTED.wireValue)
                put("assistant_text", crypto.encrypt(
                    "Tugas tertunda sebelum eksekusi. Kirim ulang untuk memulai dengan sesi baru.",
                    assistantTextAad(taskId)
                ))
                put("updated_at", System.currentTimeMillis())
            }
            val db = writableDatabase
            db.beginTransaction()
            try {
                val updated = db.update(
                    "core_tasks", queuedValues, "task_id=? AND state=?",
                    arrayOf(taskId, "QUEUED")
                )
                if (updated == 1) recordEvent(db, taskId, "lifecycle", "QUEUED", "NEEDS_INPUT", "worker_interrupted_before_start")
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }

        val interrupted = mutableListOf<TaskEnvelope>()
        val malformedTaskIds = mutableListOf<String>()
        readableDatabase.query(
            "core_tasks",
            arrayOf("task_id", "idempotency_key", "risk", "approval_required", "attempts", "max_attempts", "evidence_ref"),
            "state=?", arrayOf("RUNNING"), null, null, "updated_at ASC"
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val attempts = cursor.getInt(4).coerceIn(0, 3)
                val maxAttempts = cursor.getInt(5).coerceIn(1, 3).coerceAtLeast(attempts)
                val risk = TaskRisk.entries.firstOrNull { it.wireValue == cursor.getString(2) } ?: TaskRisk.CRITICAL
                runCatching {
                    TaskEnvelope(
                        taskId = cursor.getString(0),
                        idempotencyKey = cursor.getString(1),
                        risk = risk,
                        approvalRequired = cursor.getInt(3) != 0,
                        state = TaskState.RUNNING,
                        attempts = attempts,
                        maxAttempts = maxAttempts,
                        evidenceRef = cursor.getString(6)
                    )
                }.getOrNull()?.let(interrupted::add) ?: malformedTaskIds.add(cursor.getString(0))
            }
        }

        malformedTaskIds.forEach { taskId ->
            val values = ContentValues().apply {
                put("state", "BLOCKED")
                put("last_error_kind", FailureKind.UNKNOWN.wireValue)
                put("assistant_text", crypto.encrypt(
                    "Tugas diblokir karena metadata pemulihan tidak valid.",
                    assistantTextAad(taskId)
                ))
                put("updated_at", System.currentTimeMillis())
            }
            val db = writableDatabase
            db.beginTransaction()
            try {
                val updated = db.update("core_tasks", values, "task_id=? AND state=?", arrayOf(taskId, "RUNNING"))
                if (updated == 1) recordEvent(db, taskId, "lifecycle", "RUNNING", "BLOCKED", "invalid_recovery_metadata")
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }

        interrupted.forEach { task ->
            // The current schema stores only an evidence hash, not the evidence payload.
            // Therefore recovery cannot prove the last operation is safe to replay.
            val decision = recovery.decide(
                task = task,
                failureKind = FailureKind.WORKER_INTERRUPTED,
                sideEffectFree = false,
                evidenceAvailable = false
            )
            val nextState = if (decision.action == RecoveryAction.RETRY) {
                "QUEUED"
            } else {
                "BLOCKED"
            }
            val values = ContentValues().apply {
                put("state", nextState)
                put("last_error_kind", FailureKind.WORKER_INTERRUPTED.wireValue)
                put("assistant_text", crypto.encrypt(
                    "Tugas dihentikan ketika aplikasi tidak aktif. ${decision.reason}",
                    assistantTextAad(task.taskId)
                ))
                put("updated_at", System.currentTimeMillis())
            }
            val db = writableDatabase
            db.beginTransaction()
            try {
                val updated = db.update("core_tasks", values, "task_id=? AND state=?", arrayOf(task.taskId, "RUNNING"))
                if (updated == 1) recordEvent(db, task.taskId, "lifecycle", "RUNNING", nextState, "worker_interrupted")
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
        val runningCheckpoints = mutableListOf<Pair<String, String>>()
        readableDatabase.rawQuery(
            "SELECT task_id,step_id FROM core_checkpoints WHERE state='RUNNING' " +
                "AND task_id IN (SELECT task_id FROM core_tasks WHERE state='BLOCKED')",
            null
        ).use { cursor ->
            while (cursor.moveToNext()) runningCheckpoints += cursor.getString(0) to cursor.getString(1)
        }
        runningCheckpoints.forEach { (taskId, stepId) ->
            val db = writableDatabase
            db.beginTransaction()
            try {
                val values = ContentValues().apply {
                    put("state", "BLOCKED")
                    put("updated_at", System.currentTimeMillis())
                }
                val updated = db.update(
                    "core_checkpoints", values,
                    "task_id=? AND step_id=? AND state=?",
                    arrayOf(taskId, stepId, "RUNNING")
                )
                if (updated == 1) recordEvent(db, taskId, "checkpoint", "RUNNING", "BLOCKED", "recovery_blocked")
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
    }

    /** Aggregate recent per-task Brain DAG snapshots into a verified global control-plane view. */
    fun globalBrainObjectiveSnapshot(verifier: EvidenceVerifier): ObjectiveSnapshot {
        val db = readableDatabase
        val taskIds = mutableListOf<String>()
        db.query(
            "core_brain_snapshots", arrayOf("task_id"),
            null, null, null, null, "updated_at DESC,task_id DESC",
            MAX_GLOBAL_OBJECTIVE_SNAPSHOTS.toString()
        ).use { cursor -> while (cursor.moveToNext()) taskIds += cursor.getString(0) }
        val globalRecords = mutableListOf<id.dw.terminal.core.brain.ObjectiveRecord>()
        taskIds.forEach { taskId ->
            try {
                val snapshot = loadBrainSnapshot(db, taskId) ?: return@forEach
                val taskEngine = BrainObjectiveEngine(evidenceVerifier = { fact ->
                    val evidence = checkpointEvidence(db, taskId, fact)
                    evidence != null && fact.passed &&
                        fact.verifier == "dw.task-evidence.v1" &&
                        fact.source == "${evidence.capability}:${evidence.operation}" &&
                        verifier.verify(evidence, taskId)
                })
                taskEngine.restore(snapshot)
                fun globalId(localId: String) = sha256("$taskId:$localId").take(32)
                snapshot.records.forEach { record ->
                    val objective = record.objective.copy(
                        id = globalId(record.objective.id),
                        dependsOn = record.objective.dependsOn.map(::globalId)
                    )
                    globalRecords += record.copy(objective = objective)
                }
            } catch (_: Exception) {
                // Invalid or unauthenticated snapshots are excluded from global planning.
            }
        }
        require(globalRecords.size <= MAX_GLOBAL_OBJECTIVES) {
            "Verified global Brain objective set exceeds its bound."
        }
        val globalEngine = BrainObjectiveEngine(evidenceVerifier = { true })
        globalEngine.restore(ObjectiveSnapshot(globalRecords))
        return globalEngine.snapshot()
    }

    fun recordBrainControlEvent(kind: String, status: String) {
        require(kind.matches(Regex("[a-z][a-z0-9_.-]{0,79}")))
        require(status.length <= 80)
        val db = writableDatabase
        db.beginTransaction()
        try {
            recordEvent(
                db = db,
                taskId = "brain-control-cycle",
                eventType = "checkpoint",
                fromState = null,
                toState = status,
                reasonCode = kind
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun saveCognitiveLearningCandidate(candidateId: String, content: String) {
        require(candidateId.matches(Regex("[A-Za-z0-9_.:-]{1,96}")))
        val normalized = content.trim().take(500)
        require(normalized.isNotBlank())
        val encrypted = crypto.encrypt(normalized, learningCandidateAad(candidateId))
        val values = ContentValues().apply {
            put("candidate_id", candidateId)
            put("content_enc", encrypted)
            put("status", "pending")
            put("created_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertOrThrow("core_learning_candidates", null, values)
            db.execSQL(
                "DELETE FROM core_learning_candidates WHERE candidate_id NOT IN " +
                    "(SELECT candidate_id FROM core_learning_candidates ORDER BY created_at DESC LIMIT ?)",
                arrayOf(MAX_LEARNING_CANDIDATES)
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun recordLearningReview(
        candidateId: String,
        evidence: LearningEvaluationEvidence?,
        ownerApproved: Boolean,
        rollbackRequested: Boolean = false
    ): LearningPromotionState {
        require(candidateId.matches(Regex("[A-Za-z0-9_.:-]{1,96}")))
        val db = writableDatabase
        db.beginTransaction()
        try {
            val exists = db.rawQuery(
                "SELECT 1 FROM core_learning_candidates WHERE candidate_id=?",
                arrayOf(candidateId)
            ).use { it.moveToFirst() }
            require(exists) { "Learning candidate does not exist." }
            data class Previous(
                val id: String,
                val state: LearningPromotionState,
                val evidence: LearningEvaluationEvidence
            )
            val previous = db.rawQuery(
                "SELECT review_id,state,dataset_manifest_sha256,baseline_score_permille,candidate_score_permille,held_out_samples,regression_count,evidence_sha256,evaluator_version " +
                    "FROM core_learning_reviews WHERE candidate_id=? ORDER BY created_at DESC,review_id DESC LIMIT 1",
                arrayOf(candidateId)
            ).use { cursor ->
                if (!cursor.moveToFirst()) null else Previous(
                    cursor.getString(0),
                    LearningPromotionState.valueOf(cursor.getString(1).uppercase()),
                    LearningEvaluationEvidence(
                        cursor.getString(2), cursor.getInt(3), cursor.getInt(4),
                        cursor.getInt(5), cursor.getInt(6), cursor.getString(7), cursor.getString(8)
                    )
                )
            }
            val effectiveEvidence = evidence ?: previous?.evidence
            val current = previous?.state ?: LearningPromotionState.PENDING
            val next = LearningPromotionGate.transition(current, effectiveEvidence, ownerApproved, rollbackRequested)
            val acceptedEvidence = requireNotNull(effectiveEvidence) { "Learning review evidence is required." }
            val values = ContentValues().apply {
                put("review_id", UUID.randomUUID().toString())
                put("candidate_id", candidateId)
                put("state", next.name.lowercase())
                put("dataset_manifest_sha256", acceptedEvidence.datasetManifestSha256)
                put("baseline_score_permille", acceptedEvidence.baselineScorePermille)
                put("candidate_score_permille", acceptedEvidence.candidateScorePermille)
                put("held_out_samples", acceptedEvidence.heldOutSamples)
                put("regression_count", acceptedEvidence.regressionCount)
                put("evidence_sha256", acceptedEvidence.evidenceSha256)
                put("evaluator_version", acceptedEvidence.evaluatorVersion)
                put("owner_approved", if (ownerApproved) 1 else 0)
                put("created_at", System.currentTimeMillis())
                if (rollbackRequested) put("rollback_of", previous?.id)
            }
            db.insertOrThrow("core_learning_reviews", null, values)
            when (next) {
                LearningPromotionState.APPROVED ->
                    db.execSQL("UPDATE core_learning_candidates SET status='accepted' WHERE candidate_id=?", arrayOf(candidateId))
                LearningPromotionState.REJECTED, LearningPromotionState.ROLLED_BACK ->
                    db.execSQL("UPDATE core_learning_candidates SET status='rejected' WHERE candidate_id=?", arrayOf(candidateId))
                else -> Unit
            }
            db.setTransactionSuccessful()
            return next
        } finally {
            db.endTransaction()
        }
    }

    fun learningLifecycleSummary(): String {
        val rows = mutableListOf<String>()
        readableDatabase.rawQuery(
            "SELECT c.candidate_id,COALESCE(r.state,'pending') AS review_state,c.status " +
                "FROM core_learning_candidates c LEFT JOIN core_learning_reviews r " +
                "ON r.review_id=(SELECT review_id FROM core_learning_reviews x WHERE x.candidate_id=c.candidate_id " +
                "ORDER BY x.created_at DESC,x.review_id DESC LIMIT 1) ORDER BY c.created_at DESC LIMIT ?",
            arrayOf(MAX_LEARNING_CANDIDATES.toString())
        ).use { cursor ->
            while (cursor.moveToNext()) {
                rows += cursor.getString(0) + " review=" + cursor.getString(1) + " trust=" + cursor.getString(2)
            }
        }
        return if (rows.isEmpty()) "No learning candidates." else rows.joinToString("\n")
    }

    fun saveBrainSnapshot(taskId: String, snapshot: id.dw.terminal.core.brain.ObjectiveSnapshot) {
        require(taskId.isNotBlank() && taskId.length <= 96)
        val encoded = BrainSnapshotCodec.encode(snapshot)
        val encrypted = crypto.encrypt(encoded, brainSnapshotAad(taskId))
        val db = writableDatabase
        db.beginTransaction()
        try {
            val values = ContentValues().apply {
                put("task_id", taskId)
                put("snapshot", encrypted)
                put("updated_at", System.currentTimeMillis())
            }
            val inserted = db.insertWithOnConflict(
                "core_brain_snapshots", null, values, SQLiteDatabase.CONFLICT_REPLACE
            )
            check(inserted != -1L) { "Brain snapshot persistence failed." }
            db.execSQL(
                "DELETE FROM core_brain_snapshots WHERE task_id NOT IN " +
                    "(SELECT task_id FROM core_brain_snapshots ORDER BY updated_at DESC,task_id DESC LIMIT ?)",
                arrayOf(MAX_BRAIN_SNAPSHOTS)
            )
            recordEvent(db, taskId, "checkpoint", null, "SNAPSHOT", "brain_snapshot_saved")
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    private fun loadBrainSnapshot(db: SQLiteDatabase, taskId: String): id.dw.terminal.core.brain.ObjectiveSnapshot? =
        db.query(
            "core_brain_snapshots", arrayOf("snapshot"), "task_id=?",
            arrayOf(taskId), null, null, null, "1"
        ).use { cursor ->
            if (!cursor.moveToFirst()) null
            else BrainSnapshotCodec.decode(crypto.decrypt(cursor.getString(0), brainSnapshotAad(taskId)))
        }

    private fun checkpointEvidence(
        db: SQLiteDatabase,
        taskId: String,
        fact: BrainEvidence
    ): TaskEvidence? {
        val separator = fact.source.indexOf(':')
        if (separator <= 0 || separator == fact.source.lastIndex) return null
        val capability = fact.source.substring(0, separator)
        val operation = fact.source.substring(separator + 1)
        return db.query(
            "core_checkpoints",
            arrayOf("step_id", "output_sha256", "output_payload"),
            "task_id=? AND output_sha256=?",
            arrayOf(taskId, fact.sha256),
            null, null, "updated_at DESC", "1"
        ).use { cursor ->
            if (!cursor.moveToFirst()) return@use null
            val stepId = cursor.getString(0)
            val outputHash = cursor.getString(1) ?: return@use null
            val encryptedOutput = cursor.getString(2) ?: return@use null
            val output = crypto.decrypt(encryptedOutput, checkpointAad(taskId, stepId, "output"))
            TaskEvidence(taskId, capability, operation, output, outputHash)
        }
    }

    private fun validateBrainSnapshots(
        db: SQLiteDatabase,
        verifier: EvidenceVerifier
    ): BrainSnapshotValidation {
        val taskIds = mutableListOf<String>()
        db.query(
            "core_brain_snapshots", arrayOf("task_id"),
            null, null, null, null, "updated_at DESC,task_id DESC", MAX_BRAIN_SNAPSHOTS.toString()
        ).use { cursor -> while (cursor.moveToNext()) taskIds += cursor.getString(0) }
        var invalid = 0
        var objectiveCount = 0
        var acceptedObjectiveCount = 0
        taskIds.forEach { taskId ->
            try {
                val snapshot = loadBrainSnapshot(db, taskId)
                    ?: throw IllegalStateException("Brain snapshot disappeared during validation.")
                val engine = BrainObjectiveEngine(evidenceVerifier = { fact ->
                    val evidence = checkpointEvidence(db, taskId, fact)
                    evidence != null &&
                        fact.passed &&
                        fact.verifier == "dw.task-evidence.v1" &&
                        fact.source == "${evidence.capability}:${evidence.operation}" &&
                        verifier.verify(evidence, taskId)
                })
                engine.restore(snapshot)
                objectiveCount += snapshot.records.size
                acceptedObjectiveCount += snapshot.records.count { it.state == ObjectiveState.ACCEPTED }
            } catch (_: Exception) {
                invalid += 1
            }
        }
        return BrainSnapshotValidation(
            snapshotCount = taskIds.size,
            invalidCount = invalid,
            objectiveCount = objectiveCount,
            acceptedObjectiveCount = acceptedObjectiveCount
        )
    }

    private fun brainSnapshotAad(taskId: String) = "core_brain_snapshots:$taskId:snapshot:v1"

    fun isEncryptionKeyAvailable(): Boolean = crypto.isKeyAvailable()

    fun diagnostics(evidenceVerifier: EvidenceVerifier): CoreStoreDiagnostics {
        val db = readableDatabase
        val integrity = db.rawQuery("PRAGMA quick_check", null).use { cursor ->
            if (cursor.moveToFirst()) cursor.getString(0) else "no_result"
        }
        fun count(table: String): Int = db.rawQuery("SELECT COUNT(*) FROM $table", null).use { cursor ->
            if (cursor.moveToFirst()) cursor.getInt(0) else 0
        }
        val brainState = reconcileBrainJournal(db)
        val snapshotValidation = validateBrainSnapshots(db, evidenceVerifier)
        return CoreStoreDiagnostics(
            taskCount = count("core_tasks"),
            checkpointCount = count("core_checkpoints"),
            eventCount = count("core_task_events"),
            knowledgeCount = count("core_knowledge"),
            databaseIntegrity = integrity,
            brainState = brainState,
            brainSnapshotCount = snapshotValidation.snapshotCount,
            brainSnapshotInvalidCount = snapshotValidation.invalidCount,
            brainObjectiveCount = snapshotValidation.objectiveCount,
            brainAcceptedObjectiveCount = snapshotValidation.acceptedObjectiveCount
        )
    }

    private fun reconcileBrainJournal(db: SQLiteDatabase): ReconciledBrainState {
        val events = mutableListOf<BrainJournalEvent>()
        db.query(
            "core_task_events",
            arrayOf("event_id", "task_id", "event_type", "to_state"),
            null, null, null, null, "event_id ASC",
            (BrainStateReconciler.MAX_EVENTS + 1).toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val state = cursor.getString(3)
                val kind = when (cursor.getString(2)) {
                    "checkpoint" -> "checkpoint_written"
                    "lifecycle" -> when (state) {
                        "RUNNING" -> "task_started"
                        "COMPLETED" -> "task_accepted"
                        "BLOCKED", "FAILED" -> "task_blocked"
                        "CANCELLED" -> "task_cancelled"
                        "QUEUED" -> "task_queued"
                        "NEEDS_INPUT" -> "task_needs_input"
                        else -> "task_state_observed"
                    }
                    else -> "unknown_event"
                }
                events += BrainJournalEvent(
                    sequence = cursor.getLong(0),
                    kind = kind,
                    taskId = cursor.getString(1)
                )
            }
        }
        return BrainStateReconciler().reconcile(events)
    }

    fun exportKnowledgeSnapshot(ownerScope: String): String {
        require(ownerScope.matches(Regex("[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")))
        val knowledge = JSONArray()
        readableDatabase.query(
            "core_knowledge",
            arrayOf("entry_id", "content", "created_at", "category", "tags_json", "provenance",
                "content_sha256", "expires_at", "source_id", "source_version", "confidence", "metadata_enc"),
            "owner_scope=? AND owner_consented=1 AND (expires_at IS NULL OR expires_at>?)",
            arrayOf(ownerScope, System.currentTimeMillis().toString()),
            null, null, "created_at ASC", MAX_KNOWLEDGE_ENTRIES.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getString(0)
                val content = crypto.decrypt(cursor.getString(1), knowledgeAad(id))
                val digest = sha256(content)
                require(digest == cursor.getString(6)) { "Stored knowledge digest verification failed." }
                val metadata = JSONObject(crypto.decrypt(cursor.getString(11), knowledgeMetadataAad(id)))
                val item = JSONObject()
                    .put("id", id)
                    .put("content", content)
                    .put("content_sha256", digest)
                    .put("created_at", cursor.getLong(2))
                    .put("category", cursor.getString(3))
                    .put("tags", JSONArray(cursor.getString(4)))
                    .put("provenance", cursor.getString(5))
                    .put("source_id", cursor.getString(8))
                    .put("source_version", cursor.getString(9))
                    .put("confidence", cursor.getDouble(10))
                    .put("metadata", metadata)
                if (cursor.isNull(7)) item.put("expires_at", JSONObject.NULL) else item.put("expires_at", cursor.getLong(7))
                knowledge.put(item)
            }
        }
        val journal = JSONArray()
        readableDatabase.query(
            "core_knowledge_journal",
            arrayOf("sequence", "entry_id", "event_type", "source_id", "content_sha256",
                "previous_hash", "event_hash", "created_at"),
            null, null, null, null, "sequence ASC", KnowledgeJournalIntegrity.MAX_RECORDS.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                journal.put(JSONObject()
                    .put("sequence", cursor.getLong(0))
                    .put("entry_id", cursor.getString(1))
                    .put("event_type", cursor.getString(2))
                    .put("source_id", cursor.getString(3))
                    .put("content_sha256", cursor.getString(4))
                    .put("previous_hash", cursor.getString(5))
                    .put("event_hash", cursor.getString(6))
                    .put("created_at", cursor.getLong(7)))
            }
        }
        require(journal.length() <= 10_000) { "Knowledge journal exceeds portable backup limit." }
        return JSONObject()
            .put("schema_version", 1)
            .put("owner_scope", ownerScope)
            .put("created_at", System.currentTimeMillis())
            .put("knowledge", knowledge)
            .put("journal", journal)
            .toString()
    }

    fun restoreKnowledgeSnapshot(snapshotJson: String, ownerScope: String): String {
        val root = JSONObject(snapshotJson)
        require(root.optString("owner_scope") == ownerScope) { "Backup Owner scope does not match this device session." }
        val items = root.getJSONArray("knowledge")
        var imported = 0
        var unchanged = 0
        var quarantined = 0
        val db = writableDatabase
        db.beginTransaction()
        try {
            for (index in 0 until items.length()) {
                val item = items.getJSONObject(index)
                val id = item.getString("id")
                val content = item.getString("content").trim()
                val digest = item.getString("content_sha256")
                require(id.matches(Regex("[A-Za-z0-9._:-]{1,96}")))
                require(content.isNotEmpty() && content.length <= MAX_KNOWLEDGE_CHARS)
                require(digest == sha256(content)) { "Backup knowledge digest does not match its content." }
                val localDigest = db.rawQuery(
                    "SELECT content_sha256 FROM core_knowledge WHERE entry_id=?",
                    arrayOf(id)
                ).use { cursor -> if (cursor.moveToFirst()) cursor.getString(0) else null }
                if (localDigest == digest) {
                    unchanged++
                    continue
                }
                if (localDigest != null) {
                    PhoneCoreGovernance.requireAllowed("memory.backup", "quarantine_conflicts")
                    val quarantineId = UUID.randomUUID().toString()
                    val payload = crypto.encrypt(item.toString(), knowledgeQuarantineAad(quarantineId))
                    val values = ContentValues().apply {
                        put("quarantine_id", quarantineId)
                        put("entry_id", id)
                        put("local_digest", localDigest)
                        put("remote_digest", digest)
                        put("payload_enc", payload)
                        put("created_at", System.currentTimeMillis())
                        put("status", "pending")
                    }
                    db.insertOrThrow("core_knowledge_quarantine", null, values)
                    quarantined++
                    continue
                }
                val category = item.optString("category", "owner-note")
                val tags = item.optJSONArray("tags") ?: JSONArray()
                require(category.matches(Regex("[a-z][a-z0-9_.-]{0,63}")))
                require(tags.length() <= 32)
                val tagList = (0 until tags.length()).map { tags.getString(it) }
                require(tagList.all { it.isNotBlank() && it.length <= 80 })
                val provenance = item.optString("provenance", "encrypted-backup-import")
                val sourceId = item.optString("source_id", "encrypted-backup")
                val sourceVersion = item.optString("source_version", "1")
                val confidence = item.optDouble("confidence", 0.5)
                require(provenance.isNotBlank() && provenance.length <= 500)
                require(sourceId.isNotBlank() && sourceId.length <= 200)
                require(sourceVersion.isNotBlank() && sourceVersion.length <= 80)
                require(confidence.isFinite() && confidence in 0.0..1.0)
                val createdAt = item.optLong("created_at", 0L)
                require(createdAt > 0)
                val expiresAt = if (item.isNull("expires_at")) null else item.optLong("expires_at")
                require(expiresAt == null || expiresAt > System.currentTimeMillis())
                val metadataJson = JSONObject()
                    .put("category", category)
                    .put("tags", JSONArray(tagList))
                    .put("provenance", provenance)
                    .put("source_id", sourceId)
                    .put("source_version", sourceVersion)
                    .put("confidence", confidence)
                val values = ContentValues().apply {
                    put("entry_id", id)
                    put("content", crypto.encrypt(content, knowledgeAad(id)))
                    put("created_at", createdAt)
                    put("category", category)
                    put("tags_json", JSONArray(tagList).toString())
                    put("provenance", provenance)
                    put("content_sha256", digest)
                    if (expiresAt == null) putNull("expires_at") else put("expires_at", expiresAt)
                    put("source_id", sourceId)
                    put("source_version", sourceVersion)
                    put("confidence", confidence)
                    put("owner_scope", ownerScope)
                    put("owner_consented", 1)
                    put("metadata_enc", crypto.encrypt(metadataJson.toString(), knowledgeMetadataAad(id)))
                }
                db.insertOrThrow("core_knowledge", null, values)
                recordKnowledgeJournalEvent(db, id, sourceId, digest)
                imported++
            }
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
        val pendingQuarantine = readableDatabase.rawQuery(
            "SELECT COUNT(*) FROM core_knowledge_quarantine WHERE status='pending'",
            null
        ).use { cursor -> if (cursor.moveToFirst()) cursor.getInt(0) else 0 }
        return "restore=PASS imported=$imported unchanged=$unchanged quarantined=$quarantined pending_quarantine=$pendingQuarantine"
    }

    fun pendingKnowledgeQuarantineSummary(): List<String> {
        val rows = mutableListOf<String>()
        readableDatabase.query(
            "core_knowledge_quarantine",
            arrayOf("quarantine_id", "entry_id", "local_digest", "remote_digest", "created_at"),
            "status='pending'",
            null, null, null, "created_at DESC", "100"
        ).use { cursor ->
            while (cursor.moveToNext()) {
                rows += "quarantine_id=${cursor.getString(0)} entry_id=${cursor.getString(1)} " +
                    "local_sha256=${cursor.getString(2) ?: "none"} remote_sha256=${cursor.getString(3)} " +
                    "created_at=${cursor.getLong(4)}"
            }
        }
        return rows
    }

    private fun knowledgeQuarantineAad(quarantineId: String) = "core_knowledge_quarantine:$quarantineId:payload:v1"

    fun saveKnowledge(content: String) {
        saveTechnicalKnowledge(
            content,
            OwnerKnowledgeMetadata(
                category = "owner-note",
                provenance = "Owner direct memory entry",
                sourceId = "local-owner",
                confidence = 1.0,
                ownerConsented = true
            )
        )
    }

    /** Consent-gated encrypted technical knowledge with Python-compatible metadata fields. */
    fun saveTechnicalKnowledge(content: String, metadata: OwnerKnowledgeMetadata) {
        val normalized = content.trim()
        require(normalized.isNotEmpty() && normalized.length <= MAX_KNOWLEDGE_CHARS)
        require(metadata.ownerConsented) { "Owner consent is required before knowledge import." }
        require(metadata.category.matches(Regex("[a-z][a-z0-9_.-]{0,63}")))
        require(metadata.tags.size <= 32 && metadata.tags.all { it.isNotBlank() && it.length <= 80 })
        require(metadata.provenance.isNotBlank() && metadata.provenance.length <= 500)
        require(metadata.sourceId.isNotBlank() && metadata.sourceId.length <= 200)
        require(metadata.sourceVersion.isNotBlank() && metadata.sourceVersion.length <= 80)
        require(metadata.confidence in 0.0..1.0)
        require(metadata.ownerScope.matches(Regex("[A-Za-z0-9][A-Za-z0-9._:-]{0,127}")))
        require(metadata.expiresAt == null || metadata.expiresAt > System.currentTimeMillis())
        val id = UUID.randomUUID().toString()
        val metadataJson = JSONObject()
            .put("category", metadata.category)
            .put("tags", JSONArray(metadata.tags))
            .put("provenance", metadata.provenance)
            .put("source_id", metadata.sourceId)
            .put("source_version", metadata.sourceVersion)
            .put("confidence", metadata.confidence)
        val values = ContentValues().apply {
            put("entry_id", id)
            put("content", crypto.encrypt(normalized, knowledgeAad(id)))
            put("created_at", System.currentTimeMillis())
            put("category", metadata.category)
            put("tags_json", JSONArray(metadata.tags).toString())
            put("provenance", metadata.provenance)
            put("content_sha256", sha256(normalized))
            if (metadata.expiresAt == null) putNull("expires_at") else put("expires_at", metadata.expiresAt)
            put("source_id", metadata.sourceId)
            put("source_version", metadata.sourceVersion)
            put("confidence", metadata.confidence)
            put("owner_scope", metadata.ownerScope)
            put("owner_consented", 1)
            put("metadata_enc", crypto.encrypt(metadataJson.toString(), knowledgeMetadataAad(id)))
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertOrThrow("core_knowledge", null, values)
            recordKnowledgeJournalEvent(db, id, metadata.sourceId, sha256(normalized))
            db.execSQL(
                "DELETE FROM core_knowledge WHERE entry_id NOT IN " +
                    "(SELECT entry_id FROM core_knowledge ORDER BY created_at DESC LIMIT ?)",
                arrayOf(MAX_KNOWLEDGE_ENTRIES)
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun searchKnowledge(query: String): List<String> {
        val normalized = query.trim()
        require(normalized.isNotEmpty() && normalized.length <= MAX_KNOWLEDGE_QUERY_CHARS) {
            "Kata kunci pencarian tidak valid."
        }
        val entries = mutableListOf<Pair<Long, String>>()
        readableDatabase.query(
            "core_knowledge", arrayOf("entry_id", "content", "metadata_enc", "content_sha256", "created_at"),
            "owner_scope=? AND owner_consented=1 AND (expires_at IS NULL OR expires_at>?)",
            arrayOf("local-owner", System.currentTimeMillis().toString()),
            null, null, "created_at DESC", MAX_KNOWLEDGE_ENTRIES.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getString(0)
                val content = runCatching { crypto.decrypt(cursor.getString(1), knowledgeAad(id)) }.getOrNull() ?: continue
                if (cursor.getString(3) != sha256(content)) continue
                val metadata = runCatching {
                    JSONObject(crypto.decrypt(cursor.getString(2), knowledgeMetadataAad(id)))
                }.getOrNull() ?: continue
                if (!metadata.has("category") || !metadata.has("tags") ||
                    !metadata.has("provenance") || !metadata.has("source_id") ||
                    !metadata.has("source_version") || !metadata.has("confidence")) continue
                entries += cursor.getLong(4) to content
            }
        }
        val results = mutableListOf<String>()
        var remaining = MAX_KNOWLEDGE_OUTPUT_CHARS
        for ((_, content) in entries) {
            if (!content.contains(normalized, ignoreCase = true) || results.size >= MAX_KNOWLEDGE_RESULTS) continue
            if (remaining <= 0) break
            if (content.length > remaining) {
                val suffix = "\n[Catatan dipotong agar respons tetap dalam batas Core.]"
                val contentBudget = (remaining - suffix.length).coerceAtLeast(0)
                if (contentBudget > 0) results += content.take(contentBudget) + suffix
                break
            }
            results += content
            remaining -= content.length + 2
        }
        return results
    }

    /** Relevance-ranked retrieval over encrypted Owner notes; plaintext exists only in this bounded call. */
    /** Python KnowledgeStore retrieval parity: consent, owner scope, expiry, digest and encrypted metadata. */
    fun searchKnowledgeRelevant(query: String): List<String> {
        val normalized = query.trim()
        require(normalized.isNotEmpty() && normalized.length <= MAX_RELEVANT_QUERY_CHARS) {
            "Kueri knowledge lokal tidak valid."
        }
        val stopWords = setOf(
            "yang", "dan", "atau", "dari", "untuk", "dengan", "pada", "dalam", "adalah", "ini", "itu", "saya", "kamu",
            "apa", "bagaimana", "the", "and", "for", "with", "from", "what", "how", "please", "implement", "buat", "tolong"
        )
        val rawTerms = Regex("[\\p{L}\\p{N}_-]{2,}").findAll(normalized.lowercase())
            .map { it.value }.filter { it.length >= 3 || it in setOf("ai", "dw", "api", "db") }
            .filter { it !in stopWords }.distinct().take(64).toList()
        val aliases = mapOf(
            "c++" to "cpp", "cpp" to "cpp", "js" to "javascript", "javascript" to "javascript",
            "ts" to "typescript", "typescript" to "typescript", "py" to "python", "python" to "python",
            "golang" to "go"
        )
        val terms = (rawTerms + aliases.filterKeys { it in normalized.lowercase() }.values).distinct().take(64)
        if (terms.isEmpty()) return emptyList()
        val rows = mutableListOf<KnowledgeRow>()
        readableDatabase.query(
            "core_knowledge",
            arrayOf("entry_id", "content", "metadata_enc", "content_sha256", "created_at", "owner_scope", "owner_consented", "expires_at"),
            "owner_scope=? AND owner_consented=1 AND (expires_at IS NULL OR expires_at>?)",
            arrayOf("local-owner", System.currentTimeMillis().toString()),
            null, null, "created_at DESC", MAX_KNOWLEDGE_ENTRIES.toString()
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val id = cursor.getString(0)
                val plaintext = runCatching { crypto.decrypt(cursor.getString(1), knowledgeAad(id)) }.getOrNull() ?: continue
                val digest = cursor.getString(3)
                if (digest != sha256(plaintext)) continue
                val metadataText = runCatching {
                    crypto.decrypt(cursor.getString(2), knowledgeMetadataAad(id))
                }.getOrNull() ?: continue
                val metadata = runCatching { JSONObject(metadataText) }.getOrNull() ?: continue
                if (!metadata.has("category") || !metadata.has("tags") || !metadata.has("provenance") ||
                    !metadata.has("source_id") || !metadata.has("source_version") || !metadata.has("confidence")) continue
                val category = metadata.optString("category", "")
                val tagsArray = metadata.optJSONArray("tags") ?: continue
                val tags = (0 until tagsArray.length()).map { tagsArray.optString(it, "") }
                val provenance = metadata.optString("provenance", "")
                val sourceId = metadata.optString("source_id", "")
                val sourceVersion = metadata.optString("source_version", "")
                val confidence = metadata.optDouble("confidence", Double.NaN)
                if (category.isBlank() || provenance.isBlank() || sourceId.isBlank() || sourceVersion.isBlank() ||
                    tags.any { it.isBlank() } || !confidence.isFinite() || confidence !in 0.0..1.0) continue
                rows += KnowledgeRow(
                    content = plaintext,
                    category = category,
                    tags = tags,
                    provenance = provenance,
                    sourceId = sourceId,
                    sourceVersion = sourceVersion,
                    confidence = confidence,
                    createdAt = cursor.getLong(4)
                )
            }
        }
        val ranked = rows.mapNotNull { row ->
            val haystack = (row.content + " " + row.category + " " + row.tags.joinToString(" ") + " " +
                row.provenance + " " + row.sourceId).lowercase()
            val relevance = terms.count { it in haystack }
            if (relevance == 0) null else Pair(relevance, row)
        }.sortedWith(compareByDescending<Pair<Int, KnowledgeRow>> { it.first }.thenByDescending { it.second.createdAt })
            .take(MAX_KNOWLEDGE_RESULTS)

        val results = mutableListOf<String>()
        var remaining = MAX_KNOWLEDGE_OUTPUT_CHARS
        for ((relevance, row) in ranked) {
            if (remaining <= 0) break
            val block = "\n[OWNER KNOWLEDGE: ${row.category}; relevance=$relevance; source=${row.sourceId}; " +
                "version=${row.sourceVersion}; confidence=${"%.3f".format(java.util.Locale.ROOT, row.confidence)}; " +
                "provenance=${row.provenance}]\n${row.content.trim()}\n"
            if (block.length > remaining) {
                val suffix = "\n[Knowledge dipotong sesuai batas Core.]"
                val budget = (remaining - suffix.length).coerceAtLeast(0)
                if (budget > 0) results += block.take(budget) + suffix
                break
            }
            results += block
            remaining -= block.length + 2
        }
        return results
    }

    private data class KnowledgeRow(
        val content: String,
        val category: String,
        val tags: List<String>,
        val provenance: String,
        val sourceId: String,
        val sourceVersion: String,
        val confidence: Double,
        val createdAt: Long
    )

    private fun knowledgeAad(entryId: String) = "core_knowledge:$entryId:content:v1"
    private fun knowledgeMetadataAad(entryId: String) = "core_knowledge:$entryId:metadata:v1"
    private fun learningCandidateAad(candidateId: String) = "core_learning_candidates:$candidateId:content:v1"

    fun recordTerminalActivity(direction: String, eventType: String, messageId: String) {
        require(direction in setOf("owner_to_dw", "dw_to_owner"))
        require(eventType in setOf("message_sent", "message_received"))
        require(messageId.matches(Regex("[A-Za-z0-9._:-]{1,96}")))
        val values = ContentValues().apply {
            put("direction", direction)
            put("event_type", eventType)
            put("message_id", messageId)
            put("created_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertOrThrow("core_terminal_activity", null, values)
            db.execSQL(
                "DELETE FROM core_terminal_activity WHERE activity_id NOT IN " +
                    "(SELECT activity_id FROM core_terminal_activity ORDER BY activity_id DESC LIMIT 500)"
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun recordClientBug(area: String, exceptionType: String) {
        require(area.matches(Regex("[a-z][a-z0-9-]{1,48}")))
        require(exceptionType.matches(Regex("[A-Za-z][A-Za-z0-9_]{0,80}")))
        val values = ContentValues().apply {
            put("area", area)
            put("exception_type", exceptionType)
            put("created_at", System.currentTimeMillis())
        }
        val db = writableDatabase
        db.beginTransaction()
        try {
            db.insertOrThrow("core_client_diagnostics", null, values)
            db.execSQL(
                "DELETE FROM core_client_diagnostics WHERE diagnostic_id NOT IN " +
                    "(SELECT diagnostic_id FROM core_client_diagnostics ORDER BY diagnostic_id DESC LIMIT 500)"
            )
            db.setTransactionSuccessful()
        } finally {
            db.endTransaction()
        }
    }

    fun activityLog(): List<String> {
        val events = mutableListOf<Pair<Long, String>>()
        readableDatabase.rawQuery(
            "SELECT event_id, task_id, event_type, from_state, to_state, reason_code, created_at " +
                "FROM core_task_events ORDER BY event_id DESC LIMIT 250",
            null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val eventId = cursor.getLong(0)
                val taskId = cursor.getString(1).take(12)
                val eventType = cursor.getString(2)
                val fromState = cursor.getString(3) ?: "—"
                val toState = cursor.getString(4) ?: "—"
                val reason = cursor.getString(5)
                val createdAt = cursor.getLong(6)
                events += createdAt to "#$eventId · $createdAt · $eventType · task=$taskId · $fromState → $toState · $reason"
            }
        }
        readableDatabase.rawQuery(
            "SELECT area, exception_type, created_at FROM core_client_diagnostics ORDER BY diagnostic_id DESC LIMIT 250",
            null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val area = cursor.getString(0)
                val type = cursor.getString(1)
                val createdAt = cursor.getLong(2)
                events += createdAt to "BUG · $createdAt · $area · $type"
            }
        }
        readableDatabase.rawQuery(
            "SELECT direction, event_type, message_id, created_at FROM core_terminal_activity ORDER BY activity_id DESC LIMIT 250",
            null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                val direction = cursor.getString(0)
                val eventType = cursor.getString(1)
                val messageId = cursor.getString(2)
                val createdAt = cursor.getLong(3)
                events += createdAt to "CHAT · $createdAt · $direction · $eventType · message=$messageId"
            }
        }
        return events.sortedBy { it.first }.takeLast(300).map { it.second }
    }

    fun history(): List<CoreReply> {
        val result = mutableListOf<CoreReply>()
        readableDatabase.query(
            "core_tasks",
            arrayOf("task_id", "user_text", "assistant_text", "state"),
            null, null, null, null, "created_at DESC", "200"
        ).use { cursor ->
            while (cursor.moveToNext()) {
                result += CoreReply(
                    cursor.getString(0),
                    crypto.decrypt(cursor.getString(1), userTextAad(cursor.getString(0))),
                    crypto.decrypt(cursor.getString(2), assistantTextAad(cursor.getString(0))),
                    cursor.getString(3)
                )
            }
        }
        return result.asReversed()
    }

    private fun encryptExistingRows(db: SQLiteDatabase) {
        val rows = mutableListOf<Triple<String, String, String>>()
        db.query(
            "core_tasks", arrayOf("task_id", "user_text", "assistant_text"),
            null, null, null, null, null
        ).use { cursor ->
            while (cursor.moveToNext()) {
                rows += Triple(cursor.getString(0), cursor.getString(1), cursor.getString(2))
            }
        }
        rows.forEach { (taskId, userText, assistantText) ->
            val values = ContentValues().apply {
                put("user_text", crypto.encrypt(userText, userTextAad(taskId)))
                put("assistant_text", crypto.encrypt(assistantText, assistantTextAad(taskId)))
            }
            check(db.update("core_tasks", values, "task_id=?", arrayOf(taskId)) == 1) {
                "Core content encryption migration lost a task row."
            }
        }
    }

    private fun userTextAad(taskId: String) = "core_tasks:$taskId:user_text:v1"
    private fun assistantTextAad(taskId: String) = "core_tasks:$taskId:assistant_text:v1"

    companion object {
        private const val DATABASE_VERSION = 18
        private const val MAX_CHECKPOINT_PAYLOAD_CHARS = 100_000
        private const val MAX_KNOWLEDGE_CHARS = 4000
        private const val MAX_RELEVANT_QUERY_CHARS = 3400
        private const val MAX_KNOWLEDGE_QUERY_CHARS = 120
        private const val MAX_KNOWLEDGE_ENTRIES = 100
        private const val KNOWLEDGE_RETENTION_DAYS = 365
        private const val MAX_KNOWLEDGE_RESULTS = 5
        private const val MAX_KNOWLEDGE_OUTPUT_CHARS = 11000
        private const val MAX_BRAIN_SNAPSHOTS = 200
        private const val MAX_LEARNING_CANDIDATES = 100
        private const val MAX_GLOBAL_OBJECTIVE_SNAPSHOTS = 28
        private const val MAX_GLOBAL_OBJECTIVES = 252
    }
}
