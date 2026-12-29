package id.dw.terminal.core.brain

import java.util.Locale

/**
 * Native, model-free cognitive orchestration for the phone Core.
 * It composes explicit algorithms and existing DW memory; it is not a claim
 * of subjective consciousness and never loads or calls a language model.
 */
class NativeCognitiveEngine(
    private val conversation: BrainConversationEngine = BrainConversationEngine()
) {
    data class CausalRelation(val effect: String, val cause: String, val source: String, val certainty: String)
    data class Goal(val kind: String, val description: String, val requiresOwnerInput: Boolean)
    data class SelfModel(val identity: String, val availableCapabilities: List<String>, val externalModelRequired: Boolean, val executionAuthority: String)
    data class MemoryView(
        val episodicCount: Int,
        val semanticCount: Int,
        val proceduralCapabilityCount: Int,
        val proceduralCount: Int,
        val episodicReferences: List<String>,
        val semanticReferences: List<String>,
        val proceduralReferences: List<String>
    )
    data class Evaluation(val confidencePermille: Int, val evidenceGrounded: Boolean, val calibration: String, val warnings: List<String>)
    data class Result(
        val response: String?,
        val understanding: BrainConversationEngine.Understanding,
        val selfModel: SelfModel,
        val goal: Goal,
        val memory: MemoryView,
        val causalRelations: List<CausalRelation>,
        val hypotheses: List<String>,
        val evaluation: Evaluation,
        val learningSignal: String?,
        val cognitiveTrace: List<String>
    )

    private val semanticUnderstanding = SemanticUnderstanding(conversation)
    private val selfModelEngine = SelfModelEngine()
    private val worldModelEngine = WorldModelEngine()
    private val causalReasoningEngine = CausalReasoningEngine()
    private val hypothesisGenerationEngine = HypothesisGenerationEngine()
    private val memoryIntegrationEngine = MemoryIntegrationEngine()
    private val learningAndAdaptationEngine = LearningAndAdaptationEngine()
    private val metacognitionEngine = MetacognitionEngine()
    private val goalFormationEngine = GoalFormationEngine()
    private val nativeLanguageGenerationEngine = NativeLanguageGenerationEngine()
    private val cognitiveEvaluationEngine = CognitiveEvaluationAndCalibrationEngine()

    fun isOwnerCorrection(input: String): Boolean = learningAndAdaptationEngine.inspectFeedback(input) != null

    fun think(
        input: String,
        recentTurns: List<BrainConversationEngine.Turn>,
        savedKnowledge: List<String>,
        availableCapabilities: Collection<String>,
        precomputedUnderstanding: BrainConversationEngine.Understanding? = null,
        onStage: (String) -> Unit = {}
    ): Result {
        require(input.isNotBlank() && input.length <= MAX_INPUT_CHARS)
        require(recentTurns.size <= MAX_MEMORY_ITEMS && savedKnowledge.size <= MAX_MEMORY_ITEMS)
        require(availableCapabilities.size <= MAX_CAPABILITIES)
        val trace = mutableListOf<String>()
        fun stage(name: String) { trace += name; onStage(name) }

        stage("observe")
        val normalized = BrainLanguage.normalize(input.trim().lowercase(Locale.ROOT))
        val self = selfModelEngine.inspect(availableCapabilities)
        val memory = memoryIntegrationEngine.integrate(recentTurns, savedKnowledge, self.availableCapabilities)

        stage("understand")
        val understanding = precomputedUnderstanding ?: semanticUnderstanding.understand(normalized, recentTurns, savedKnowledge)

        stage("model_world")
        val world = worldModelEngine.build(normalized, recentTurns, savedKnowledge)
        val causal = causalReasoningEngine.reason(normalized, world.explicitRelations)

        stage("reason")
        val symbolicAnswer = BrainLogic.solve(normalized)
        val hypotheses = hypothesisGenerationEngine.generate(normalized)
        val goal = goalFormationEngine.form(understanding, normalized)

        stage("learn_and_adapt")
        val learningSignal = learningAndAdaptationEngine.inspectFeedback(normalized)
        if (learningSignal != null) stage("learning_candidate_unverified")

        stage("metacognition")
        val meta = metacognitionEngine.inspect(understanding, symbolicAnswer, causal, hypotheses, memory)

        stage("language_generation")
        val response = nativeLanguageGenerationEngine.compose(
            understanding, symbolicAnswer, causal, hypotheses, memory, learningSignal
        )

        stage("evaluate_and_calibrate")
        val evaluation = cognitiveEvaluationEngine.evaluate(
            response, symbolicAnswer, causal, hypotheses, memory, meta.confidencePermille
        )
        stage("cycle_complete")
        return Result(response, understanding, self, goal, memory, causal, hypotheses, evaluation, learningSignal, trace.toList())
    }

    private class SemanticUnderstanding(private val delegate: BrainConversationEngine) {
        fun understand(input: String, turns: List<BrainConversationEngine.Turn>, knowledge: List<String>) =
            delegate.understand(input, turns, knowledge)
    }

    private class SelfModelEngine {
        fun inspect(capabilities: Collection<String>) = SelfModel(
            "DW Phone Core",
            capabilities.map { it.take(96) }.distinct().sorted().take(MAX_CAPABILITIES),
            false,
            "Owner policy only; reasoning cannot grant permissions"
        )
    }

    private class WorldModelEngine {
        data class WorldView(val explicitRelations: List<CausalRelation>)
        fun build(input: String, turns: List<BrainConversationEngine.Turn>, knowledge: List<String>): WorldView {
            val reasoner = CausalReasoningEngine()
            val relations = buildList {
                addAll(reasoner.extract(input, "current_input"))
                knowledge.take(MAX_MEMORY_ITEMS).forEach { addAll(reasoner.extract(it, "semantic_memory")) }
                turns.takeLast(MAX_MEMORY_ITEMS).forEach { turn ->
                    addAll(reasoner.extract(turn.userText, "episodic_user_memory"))
                    addAll(reasoner.extract(turn.assistantText, "episodic_dw_memory"))
                }
            }.distinctBy { it.effect.lowercase(Locale.ROOT) + "|" + it.cause.lowercase(Locale.ROOT) }
            return WorldView(relations.take(MAX_RELATIONS))
        }
    }

    private class CausalReasoningEngine {
        private val patterns = listOf(
            Regex("""^(.{2,180}?)\s+(?:terjadi\s+)?karena\s+(.{2,180})$""", RegexOption.IGNORE_CASE),
            Regex("""^(.{2,180}?)\s+disebabkan\s+oleh\s+(.{2,180})$""", RegexOption.IGNORE_CASE),
            Regex("""^(.{2,180}?)\s+akibat\s+dari\s+(.{2,180})$""", RegexOption.IGNORE_CASE),
            Regex("""^(.{2,180}?)\s+sebab\s+(.{2,180})$""", RegexOption.IGNORE_CASE)
        )
        fun extract(text: String, source: String): List<CausalRelation> {
            val normalized = text.trim().trimEnd('.', '?', '!')
            val match = patterns.firstNotNullOfOrNull { it.find(normalized) } ?: return emptyList()
            val effect = match.groupValues[1].trim()
            val cause = match.groupValues[2].trim()
            if (effect.isBlank() || cause.isBlank() || effect.equals(cause, true)) return emptyList()
            return listOf(CausalRelation(effect, cause, source, "owner_stated_not_independently_verified"))
        }
        fun reason(input: String, known: List<CausalRelation>): List<CausalRelation> {
            val direct = extract(input, "current_input")
            if (direct.isNotEmpty()) return direct
            val query = input.lowercase(Locale.ROOT)
            if (listOf("kenapa", "mengapa", "why").none { it in query }) return emptyList()
            val terms = query.split(Regex("""[^\p{L}\p{N}]+""")).filter { it.length > 2 }.toSet()
            return known.filter { relation ->
                relation.effect.lowercase(Locale.ROOT).split(Regex("""[^\p{L}\p{N}]+""")).any { it in terms }
            }.take(MAX_RELATIONS)
        }
    }

    private class HypothesisGenerationEngine {
        private data class Signal(val terms: Set<String>, val hypothesis: String)
        private val signals = listOf(
            Signal(setOf("permission", "izin", "denied", "forbidden", "akses ditolak"), "Izin atau otorisasi yang tidak tersedia mungkin menghalangi operasi."),
            Signal(setOf("lifecycle", "onstop", "onstart", "activity destroyed", "service berhenti", "restart"), "Perubahan lifecycle mungkin menghentikan atau memutus proses."),
            Signal(setOf("network", "internet", "timeout", "http", "socket", "koneksi"), "Koneksi, endpoint, TLS, atau batas waktu mungkin menjadi penyebab."),
            Signal(setOf("database", "sqlite", "d1", "memory", "database locked", "corrupt"), "Pembacaan, transaksi, migrasi, atau integritas penyimpanan mungkin bermasalah."),
            Signal(setOf("dependency", "gradle", "import", "unresolved reference", "version"), "Versi dependency, konfigurasi plugin, atau simbol mungkin tidak tersedia."),
            Signal(setOf("race", "concurrent", "mutex", "deadlock", "double", "duplikat"), "Urutan event, konkurensi, atau operasi terduplikasi mungkin berpengaruh."),
            Signal(setOf("format", "parse", "json", "invalid", "empty", "kosong"), "Kontrak input, format data, atau validasi batas mungkin tidak terpenuhi.")
        )
        fun generate(input: String): List<String> {
            val query = input.lowercase(Locale.ROOT)
            val diagnostic = listOf("error", "gagal", "failure", "bug", "tidak bekerja", "bermasalah", "exception", "crash").any { it in query }
            if (!diagnostic) return emptyList()
            val matches = signals.mapNotNull { signal ->
                val score = signal.terms.count { it in query }
                if (score == 0) null else score to signal.hypothesis
            }.sortedByDescending { it.first }.take(MAX_HYPOTHESES).map { it.second }
            return matches.ifEmpty {
                listOf("Penyebab belum dapat dipersempit; diperlukan log, kondisi saat masalah muncul, dan langkah reproduksi.")
            }
        }
    }

    private class MemoryIntegrationEngine {
        fun integrate(turns: List<BrainConversationEngine.Turn>, knowledge: List<String>, capabilities: List<String>): MemoryView {
            val procedures = turns.takeLast(MAX_MEMORY_ITEMS).flatMap { turn ->
                turn.assistantText.lineSequence().map { it.trim() }.filter { line ->
                    line.matches(Regex("""^(?:[1-9][0-9]*[.)]|[-*])\s+.+""")) ||
                        Regex("""(?i)\b(?:langkah|step|prosedur|gunakan|jalankan)\b""").containsMatchIn(line)
                }.map { it.take(120) }.toList()
            }.distinct().take(MAX_MEMORY_ITEMS)
            return MemoryView(
                episodicCount = turns.size,
                semanticCount = knowledge.size,
                proceduralCapabilityCount = capabilities.size,
                proceduralCount = procedures.size,
                episodicReferences = turns.takeLast(MAX_MEMORY_ITEMS).mapIndexed { index, turn ->
                    "episode_" + (index + 1) + ":" + turn.userText.take(48)
                },
                semanticReferences = knowledge.take(MAX_MEMORY_ITEMS).mapIndexed { index, fact ->
                    "semantic_" + (index + 1) + ":" + fact.take(48)
                },
                proceduralReferences = procedures
            )
        }
    }

    private class LearningAndAdaptationEngine {
        private val corrections = listOf("jawaban salah", "itu salah", "keliru", "tidak benar", "bukan begitu", "jawabanmu salah", "koreksi:", "koreksinya")
        fun inspectFeedback(input: String): String? =
            input.trim().take(500).takeIf { value -> corrections.any { value.lowercase(Locale.ROOT).contains(it) } }
    }

    private class MetacognitionEngine {
        fun inspect(
            understanding: BrainConversationEngine.Understanding,
            symbolic: String?,
            causal: List<CausalRelation>,
            hypotheses: List<String>,
            memory: MemoryView
        ): Evaluation {
            val warnings = mutableListOf<String>()
            var confidence = understanding.confidencePermille
            when {
                symbolic != null -> confidence = maxOf(confidence, 820)
                hypotheses.isNotEmpty() -> { confidence = minOf(confidence, 450); warnings += "Hipotesis belum diverifikasi." }
                causal.isNotEmpty() -> { confidence = minOf(confidence, 700); warnings += "Relasi sebab-akibat berasal dari pernyataan, belum diuji independen." }
            }
            if (memory.episodicCount == 0 && memory.semanticCount == 0) {
                confidence = minOf(confidence, 550)
                warnings += "Tidak ada konteks memori relevan."
            }
            return Evaluation(confidence.coerceIn(0, 1000), symbolic != null || causal.isNotEmpty() || memory.semanticCount > 0,
                "heuristic_not_empirically_calibrated", warnings)
        }
    }

    private class GoalFormationEngine {
        fun form(understanding: BrainConversationEngine.Understanding, input: String): Goal {
            val kind = when (understanding.intent) {
                BrainConversationEngine.Intent.CODE_REQUEST -> "produce_code_plan"
                BrainConversationEngine.Intent.CODE_REVIEW -> "review_evidence"
                BrainConversationEngine.Intent.ACTION_REQUEST -> "plan_authorized_action"
                BrainConversationEngine.Intent.CONTEXT_REFERENCE -> "continue_context"
                BrainConversationEngine.Intent.DOMAIN_QUERY, BrainConversationEngine.Intent.GENERAL_QUESTION -> "answer_with_evidence"
                BrainConversationEngine.Intent.AMBIGUOUS, BrainConversationEngine.Intent.UNKNOWN -> "clarify_or_retrieve"
                else -> "respond_to_owner"
            }
            return Goal(kind, input.trim().take(240),
                understanding.needsClarification || understanding.intent == BrainConversationEngine.Intent.ACTION_REQUEST)
        }
    }

    private class NativeLanguageGenerationEngine {
        fun compose(
            understanding: BrainConversationEngine.Understanding,
            symbolic: String?,
            causal: List<CausalRelation>,
            hypotheses: List<String>,
            memory: MemoryView,
            learningSignal: String?
        ): String? {
            if (symbolic != null) return "Hasil penalaran dari hubungan yang dinyatakan: $symbolic Kesimpulan ini hanya berlaku pada premis yang diberikan."
            if (causal.isNotEmpty()) {
                val relation = causal.first()
                return "Dari informasi yang dinyatakan, " + relation.effect + " berkaitan sebagai akibat dengan " +
                    relation.cause + ". Ini masih hubungan yang dilaporkan (" + relation.certainty +
                    "), dan belum diverifikasi secara independen."
            }
            if (hypotheses.isNotEmpty()) return buildString {
                append("Saya membentuk hipotesis awal dari gejala yang disebutkan, bukan menetapkan penyebab:\n")
                hypotheses.forEachIndexed { index, hypothesis -> append(index + 1).append(". ").append(hypothesis).append('\n') }
                append("Untuk mengujinya, diperlukan log lengkap, kondisi saat masalah muncul, dan langkah reproduksi.")
            }.take(MAX_RESPONSE_CHARS)
            if (learningSignal != null) return "Koreksi Owner terdeteksi sebagai sinyal pembelajaran yang belum diverifikasi. " +
                "Informasi ini belum dipromosikan menjadi fakta atau aturan sampai ada bukti dan validasi."
            if (understanding.intent == BrainConversationEngine.Intent.CONTEXT_REFERENCE && memory.episodicCount > 0) {
                return "Konteks aktif memuat " + memory.episodicCount + " episode, " + memory.semanticCount +
                    " referensi semantik, dan " + memory.proceduralCount +
                    " pola prosedural dari hasil tugas sebelumnya. Sebutkan bagian yang ingin dilanjutkan agar konteksnya tepat."
            }
            return null
        }
    }

    private class CognitiveEvaluationAndCalibrationEngine {
        fun evaluate(
            response: String?,
            symbolic: String?,
            causal: List<CausalRelation>,
            hypotheses: List<String>,
            memory: MemoryView,
            initialConfidence: Int
        ): Evaluation {
            val warnings = mutableListOf<String>()
            var confidence = initialConfidence
            val grounded = response != null && (symbolic != null || causal.isNotEmpty() || hypotheses.isNotEmpty() || memory.semanticCount > 0)
            when {
                symbolic != null -> confidence = maxOf(confidence, 850)
                hypotheses.isNotEmpty() -> { confidence = minOf(confidence, 450); warnings += "Output berisi hipotesis, bukan kesimpulan." }
                causal.isNotEmpty() -> { confidence = minOf(confidence, 700); warnings += "Relasi kausal belum diuji independen." }
                !grounded -> { confidence = minOf(confidence, 300); warnings += "Tidak ada dasar yang cukup untuk jawaban mandiri." }
            }
            return Evaluation(confidence.coerceIn(0, 1000), grounded, "heuristic_not_empirically_calibrated", warnings.distinct())
        }
    }

    companion object {
        private const val MAX_INPUT_CHARS = 12000
        private const val MAX_MEMORY_ITEMS = 8
        private const val MAX_CAPABILITIES = 64
        private const val MAX_RELATIONS = 12
        private const val MAX_HYPOTHESES = 4
        private const val MAX_RESPONSE_CHARS = 4000
    }
}
