package id.dw.terminal.core.inference

/**
 * Provider-neutral local inference contract. A provider is usable only when it can
 * prove that a model is loaded and can generate without network fallback.
 */
interface LocalInferenceProvider {
    val isAvailable: Boolean
    val loadedModelSha256: String?

    suspend fun generate(
        prompt: String,
        maxOutputTokens: Int,
        cancellationRequested: () -> Boolean,
        onLifecycleEvent: (String) -> Unit = {},
        onToken: (String) -> Unit = {}
    ): String
}

/** Explicit placeholder until a native Android GGUF runtime is implemented. */
class UnavailableLocalInferenceProvider : LocalInferenceProvider {
    override val isAvailable: Boolean = false
    override val loadedModelSha256: String? = null

    override suspend fun generate(
        prompt: String,
        maxOutputTokens: Int,
        cancellationRequested: () -> Boolean,
        onLifecycleEvent: (String) -> Unit,
        onToken: (String) -> Unit
    ): String {
        throw IllegalStateException("Native Android local inference engine is not installed.")
    }
}
