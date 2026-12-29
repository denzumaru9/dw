package id.dw.terminal.core.brain

import java.security.MessageDigest

/** Provenance-only manifest; it stores no URI, file path, or raw media bytes. */
data class MediaEvidenceManifest(
    val sourceLabel: String,
    val mimeType: String,
    val extractionStatus: String,
    val inputSha256: String,
    val extractedTextSha256: String?,
    val extractedCharacters: Int,
    val provenance: String,
    val createdAt: Long
) {
    init {
        require(sourceLabel.isNotBlank() && sourceLabel.length <= 160)
        require(mimeType.length <= 120)
        require(extractionStatus in setOf("EXTRACTED_TEXT", "EXTRACTED_FRAMES", "PROCESSOR_UNAVAILABLE", "UNSUPPORTED"))
        require(inputSha256.matches(Regex("[0-9a-f]{64}")))
        require(extractedTextSha256 == null || extractedTextSha256.matches(Regex("[0-9a-f]{64}")))
        require(extractedCharacters in 0..100_000)
        require(provenance == "explicit_document_picker")
        require(createdAt > 0)
    }

    fun auditLine(): String =
        "media source=$sourceLabel mime=$mimeType status=$extractionStatus input_sha256=$inputSha256 " +
            "text_sha256=${extractedTextSha256 ?: "none"} chars=$extractedCharacters provenance=$provenance"

    companion object {
        fun create(
            sourceLabel: String,
            mimeType: String,
            extractionStatus: String,
            inputSha256: String,
            extractedText: String,
            createdAt: Long = System.currentTimeMillis()
        ): MediaEvidenceManifest {
            val textDigest = if (extractedText.isBlank()) null else sha256(extractedText)
            return MediaEvidenceManifest(
                sourceLabel = sourceLabel,
                mimeType = mimeType,
                extractionStatus = extractionStatus,
                inputSha256 = inputSha256,
                extractedTextSha256 = textDigest,
                extractedCharacters = extractedText.length.coerceAtMost(100_000),
                provenance = "explicit_document_picker",
                createdAt = createdAt
            )
        }

        private fun sha256(value: String): String =
            MessageDigest.getInstance("SHA-256")
                .digest(value.toByteArray(Charsets.UTF_8))
                .joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }
}

/** Learning cannot be promoted by a training loss alone or by unverified feedback. */
data class LearningEvaluationEvidence(
    val datasetManifestSha256: String,
    val baselineScorePermille: Int,
    val candidateScorePermille: Int,
    val heldOutSamples: Int,
    val regressionCount: Int,
    val evidenceSha256: String,
    val evaluatorVersion: String
) {
    init {
        require(datasetManifestSha256.matches(Regex("[0-9a-f]{64}")))
        require(evidenceSha256.matches(Regex("[0-9a-f]{64}")))
        require(baselineScorePermille in 0..1000 && candidateScorePermille in 0..1000)
        require(heldOutSamples in 0..100_000 && regressionCount in 0..100_000)
        require(evaluatorVersion.matches(Regex("[A-Za-z0-9._-]{1,64}")))
    }

    fun qualifies(): Boolean =
        heldOutSamples >= MIN_HELD_OUT_SAMPLES &&
            candidateScorePermille > baselineScorePermille &&
            regressionCount == 0

    companion object { const val MIN_HELD_OUT_SAMPLES = 20 }
}

enum class LearningPromotionState { PENDING, EVALUATED, APPROVED, REJECTED, ROLLED_BACK }

object LearningPromotionGate {
    fun transition(
        current: LearningPromotionState,
        evidence: LearningEvaluationEvidence?,
        ownerApproved: Boolean,
        rollbackRequested: Boolean = false
    ): LearningPromotionState {
        if (rollbackRequested) {
            require(current == LearningPromotionState.APPROVED)
            return LearningPromotionState.ROLLED_BACK
        }
        return when (current) {
            LearningPromotionState.PENDING -> {
                require(evidence != null)
                if (evidence.qualifies()) LearningPromotionState.EVALUATED else LearningPromotionState.REJECTED
            }
            LearningPromotionState.EVALUATED -> {
                require(evidence != null && evidence.qualifies())
                if (ownerApproved) LearningPromotionState.APPROVED else LearningPromotionState.EVALUATED
            }
            else -> throw IllegalStateException("Terminal learning state cannot be promoted again.")
        }
    }
}
