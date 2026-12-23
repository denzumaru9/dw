package id.dw.terminal

import android.content.Context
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
    private val modelDirectory = File(context.applicationContext.filesDir, "models").canonicalFile
    @Volatile
    private var loaded = false

    init {
        if (!modelDirectory.exists() && !modelDirectory.mkdirs()) {
            throw IllegalStateException("Direktori model lokal tidak dapat dibuat.")
        }
    }

    override suspend fun loadModel(modelFile: File) {
        val canonical = modelFile.canonicalFile
        require(canonical.parentFile == modelDirectory) {
            "Model harus berada di direktori privat aplikasi files/models."
        }
        require(canonical.isFile && canonical.extension.equals("gguf", ignoreCase = true)) {
            "Pilih file GGUF lokal yang valid."
        }
        require(canonical.length() > 0L) { "File model kosong." }

        withContext(Dispatchers.IO) {
            loaded = LlamaCppNative.nativeLoadModel(
                canonical.absolutePath,
                DEFAULT_CONTEXT_TOKENS,
                DEFAULT_THREADS
            )
            check(loaded) { "llama.cpp tidak berhasil memuat model lokal." }
        }
    }

    override suspend fun generate(prompt: String, maxTokens: Int): String {
        require(prompt.isNotBlank()) { "Prompt tidak boleh kosong." }
        require(prompt.toByteArray(Charsets.UTF_8).size <= MAX_PROMPT_BYTES) {
            "Prompt melewati batas 12000 byte."
        }
        require(maxTokens in 1..MAX_OUTPUT_TOKENS) {
            "Batas output harus 1–$MAX_OUTPUT_TOKENS token."
        }
        check(loaded) { "Muat model GGUF lokal sebelum memulai inferensi." }

        return withContext(Dispatchers.Default) {
            LlamaCppNative.nativeGenerate(prompt, maxTokens)
        }
    }

    override fun cancel() {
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
        const val MAX_PROMPT_BYTES = 12_000
    }
}
