package id.dw.terminal

import android.content.Context
import org.json.JSONException
import org.json.JSONObject
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.File

/**
 * Explicit, local-only llama.cpp engine. It never downloads a model.
 *
 * A caller must first place an owner-selected GGUF file in the app-private
 * files/models directory and then explicitly call loadModel().
 */
class LlamaCppLocalInferenceEngine(context: Context) : LocalInferenceEngine {
    private val appContext = context.applicationContext
    private val modelDirectory = File(appContext.filesDir, "models").canonicalFile
    @Volatile
    private var loaded = false
    @Volatile
    private var cancellationRequested = false

    init {
        if (!modelDirectory.exists() && !modelDirectory.mkdirs()) {
            throw IllegalStateException("Direktori model lokal tidak dapat dibuat.")
        }
    }

    override suspend fun loadModel(modelFile: File) {
        val canonical = LocalModelFilePolicy.validate(modelFile, modelDirectory)
        val device = withContext(Dispatchers.IO) { DeviceCapabilities.capture(appContext) }
        LocalModelLoadPolicy.validate(canonical, device)

        withContext(Dispatchers.IO) {
            loaded = LlamaCppNative.nativeLoadModel(
                canonical.absolutePath,
                DEFAULT_CONTEXT_TOKENS,
                DEFAULT_THREADS
            )
            check(loaded) { "llama.cpp tidak berhasil memuat model lokal." }
        }
    }

    override suspend fun generate(prompt: String, maxTokens: Int): String =
        generateInternal(prompt, maxTokens, jsonMode = false)

    override suspend fun generateStructured(prompt: String, maxTokens: Int): String {
        val output = generateInternal(prompt, maxTokens, jsonMode = true)
        return try {
            JSONObject(output).toString()
        } catch (_: JSONException) {
            throw IllegalStateException("Model lokal tidak menghasilkan objek JSON yang valid.")
        }
    }

    private suspend fun generateInternal(
        prompt: String,
        maxTokens: Int,
        jsonMode: Boolean
    ): String {
        require(prompt.isNotBlank()) { "Prompt tidak boleh kosong." }
        require(prompt.toByteArray(Charsets.UTF_8).size <= MAX_PROMPT_BYTES) {
            "Prompt melewati batas 12000 byte."
        }
        require(maxTokens in 1..MAX_OUTPUT_TOKENS) {
            "Batas output harus 1–$MAX_OUTPUT_TOKENS token."
        }
        check(loaded) { "Muat model GGUF lokal sebelum memulai inferensi." }
        if (cancellationRequested) {
            cancellationRequested = false
            throw IllegalStateException("Inferensi lokal dibatalkan.")
        }
        return withContext(Dispatchers.Default) {
            try {
                LlamaCppNative.nativeResetCancellation()
                if (cancellationRequested) {
                    LlamaCppNative.nativeCancel()
                    throw IllegalStateException("Inferensi lokal dibatalkan.")
                }
                LlamaCppNative.nativeGenerate(prompt, maxTokens, jsonMode).also { output ->
                    require(output.toByteArray(Charsets.UTF_8).size <= MAX_OUTPUT_BYTES) {
                        "Balasan model lokal melewati batas ukuran."
                    }
                }
            } finally {
                cancellationRequested = false
            }
        }
    }

    override fun cancel() {
        cancellationRequested = true
        if (loaded) LlamaCppNative.nativeCancel()
    }

    override fun close() {
        if (loaded) {
            LlamaCppNative.nativeRelease()
            loaded = false
        }
    }

    companion object {
        const val DEFAULT_CONTEXT_TOKENS = 512
        const val DEFAULT_THREADS = 2
        const val MAX_OUTPUT_TOKENS = 128
        const val MAX_OUTPUT_BYTES = 8_192
        const val MAX_PROMPT_BYTES = 12_000
    }
}
