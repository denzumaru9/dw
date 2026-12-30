package id.dw.terminal.core.brain

import java.security.MessageDigest

/**
 * Outcome from one frozen held-out task. The evaluator accepts only paired
 * baseline/candidate outcomes for the same task identity.
 */
data class LearningBenchmarkObservation(
    val taskId: String,
    val baselinePassed: Boolean,
    val candidatePassed: Boolean
)

/**
 * Immutable evidence consumed by the Owner-gated promotion state machine.
 * Construction is internal so callers cannot bypass the benchmark scorer.
 */
data class LearningEvaluationEvidence internal constructor(
    val datasetManifestSha256: String,
    val baselineScorePermille: Int,
    val candidateScorePermille: Int,
    val heldOutSamples: Int,
    val regressionCount: Int,
    val evidenceSha256: String,
    val evaluatorVersion: String
) {
    init {
        require(datasetManifestSha256.matches(SHA256))
        require(evidenceSha256.matches(SHA256))
        require(baselineScorePermille in 0..1000)
        require(candidateScorePermille in 0..1000)
        require(heldOutSamples in 0..MAX_HELD_OUT_SAMPLES)
        require(regressionCount in 0..heldOutSamples)
        require(evaluatorVersion.matches(Regex("[A-Za-z0-9._-]{1,64}")))
    }

    val qualifiesForOwnerReview: Boolean
        get() = heldOutSamples >= MIN_HELD_OUT_SAMPLES && candidateScorePermille > baselineScorePermille && regressionCount == 0

    /** Compatibility accessor used by existing media-evidence acceptance checks. */
    fun qualifies(): Boolean = qualifiesForOwnerReview

    companion object {
        private val SHA256 = Regex("[0-9a-f]{64}")
        private const val MIN_HELD_OUT_SAMPLES = 30
        private const val MAX_HELD_OUT_SAMPLES = 512
    }
}

/**
 * Deterministic paired benchmark scorer. It does not execute a model or claim
 * that supplied outcomes are independently attested; it validates coverage,
 * calculates scores, and hashes the exact evidence envelope.
 */
object LearningBenchmarkEvaluator {
    const val VERSION = "dw-heldout-evaluator-v1"
    private const val MIN_SAMPLES = 30
    private const val MAX_SAMPLES = 512

    fun evaluate(
        datasetManifestSha256: String,
        runId: String,
        observations: List<LearningBenchmarkObservation>
    ): LearningEvaluationEvidence {
        require(datasetManifestSha256.matches(Regex("[0-9a-f]{64}"))) { "Invalid frozen dataset manifest digest." }
        require(runId.matches(Regex("[A-Za-z0-9_.:-]{1,96}"))) { "Invalid benchmark run identity." }
        require(observations.size in MIN_SAMPLES..MAX_SAMPLES) { "Held-out benchmark sample count is outside the trusted minimum and maximum." }
        require(observations.all { it.taskId.matches(Regex("[A-Za-z0-9_.:-]{1,96}")) }) {
            "Benchmark task identity is invalid."
        }
        require(observations.map { it.taskId }.toSet().size == observations.size) {
            "Duplicate held-out task identities are not allowed."
        }
        val ordered = observations.sortedBy { it.taskId }
        val baselinePassed = ordered.count { it.baselinePassed }
        val candidatePassed = ordered.count { it.candidatePassed }
        val regressions = ordered.count { it.baselinePassed && !it.candidatePassed }
        val baselineScore = baselinePassed * 1000 / ordered.size
        val candidateScore = candidatePassed * 1000 / ordered.size
        val canonical = buildString {
            append(VERSION).append('\n')
            append(runId).append('\n')
            append(datasetManifestSha256).append('\n')
            ordered.forEach {
                append(it.taskId).append('|')
                    .append(if (it.baselinePassed) '1' else '0').append('|')
                    .append(if (it.candidatePassed) '1' else '0').append('\n')
            }
        }
        return LearningEvaluationEvidence(
            datasetManifestSha256 = datasetManifestSha256,
            baselineScorePermille = baselineScore,
            candidateScorePermille = candidateScore,
            heldOutSamples = ordered.size,
            regressionCount = regressions,
            evidenceSha256 = sha256(canonical),
            evaluatorVersion = VERSION
        )
    }

    private fun sha256(value: String): String =
        MessageDigest.getInstance("SHA-256").digest(value.toByteArray(Charsets.UTF_8))
            .joinToString("") { "%02x".format(it.toInt() and 0xff) }
}

enum class LearningPromotionState {
    PENDING, EVALUATED, APPROVED, REJECTED, ROLLED_BACK
}

/** Promotion is impossible without measured improvement and explicit Owner approval. */
object LearningPromotionGate {
    fun transition(
        current: LearningPromotionState,
        evidence: LearningEvaluationEvidence?,
        ownerApproved: Boolean,
        rollbackRequested: Boolean
    ): LearningPromotionState {
        requireNotNull(evidence) { "Learning review evidence is required." }
        if (rollbackRequested) {
            require(current == LearningPromotionState.APPROVED) {
                "Only an approved candidate can be rolled back."
            }
            return LearningPromotionState.ROLLED_BACK
        }
        require(current != LearningPromotionState.ROLLED_BACK) {
            "A rolled-back candidate cannot be promoted again."
        }
        if (!evidence.qualifiesForOwnerReview) {
            require(!ownerApproved) { "Owner approval cannot override a failed benchmark gate." }
            return LearningPromotionState.REJECTED
        }
        if (ownerApproved) {
            require(current == LearningPromotionState.EVALUATED || current == LearningPromotionState.APPROVED) {
                "A candidate must pass evaluation before Owner approval."
            }
            return LearningPromotionState.APPROVED
        }
        return if (current == LearningPromotionState.APPROVED) {
            LearningPromotionState.APPROVED
        } else {
            LearningPromotionState.EVALUATED
        }
    }
}
