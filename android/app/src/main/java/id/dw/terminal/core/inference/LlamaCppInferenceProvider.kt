package id.dw.terminal.core.inference

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/** JNI bindings to the pinned llama.cpp CPU runtime. */
internal object LlamaCppNative {
    val isLibraryLoaded: Boolean = runCatching {
        System.loadLibrary("dw_llama_jni")
    }.isSuccess

    @JvmStatic external fun nativeLoadModel(path: String, contextTokens: Int, threads: Int): Long
    @JvmStatic external fun nativeGenerate(handle: Long, prompt: String, maxOutputTokens: Int): String
    @JvmStatic external fun nativeCancel(handle: Long)
    @JvmStatic external fun nativeRelease(handle: Long)
}

/** Single-session, CPU-only GGUF provider. No network or external provider fallback exists. */
class LlamaCppInferenceProvider : LocalInferenceProvider, AutoCloseable {
    @Volatile private var nativeHandle: Long = 0L
    @Volatile private var modelHash: String? = null
    @Volatile private var cancellationFlag: Boolean = false

    override val isAvailable: Boolean
        get() = nativeHandle != 0L && LlamaCppNative.isLibraryLoaded

    override val loadedModelSha256: String?
        get() = modelHash

    suspend fun loadModel(info: LocalModelInfo) = withContext(Dispatchers.IO) {
        require(info.preflight.accepted) { info.preflight.reason }
        check(LlamaCppNative.isLibraryLoaded) {
            "Native llama.cpp library is unavailable for this device ABI."
        }
        unload()
        val loaded = LlamaCppNative.nativeLoadModel(
            info.file.canonicalPath,
            info.preflight.contextTokens,
            info.preflight.recommendedThreads
        )
        check(loaded != 0L) { "llama.cpp did not return a valid model session." }
        nativeHandle = loaded
        modelHash = info.sha256
    }

    override suspend fun generate(
        prompt: String,
        maxOutputTokens: Int,
        cancellationRequested: () -> Boolean
    ): String = coroutineScope {
        require(prompt.isNotBlank() && prompt.length <= MAX_PROMPT_CHARS)
        require(maxOutputTokens in 1..MAX_OUTPUT_TOKENS)
        cancellationFlag = false
        val handle = nativeHandle
        check(handle != 0L) { "Local GGUF model is not loaded." }
        if (cancellationRequested()) throw CancellationException("Local generation was cancelled.")

        val generation = async(Dispatchers.IO) {
            LlamaCppNative.nativeGenerate(handle, prompt, maxOutputTokens)
        }
        try {
            while (!generation.isCompleted) {
                if (cancellationRequested() || cancellationFlag) LlamaCppNative.nativeCancel(handle)
                delay(CANCEL_POLL_MS)
            }
            val output = generation.await()
            if (cancellationRequested() || cancellationFlag) throw CancellationException("Local generation was cancelled.")
            output
        } catch (cancelled: CancellationException) {
            LlamaCppNative.nativeCancel(handle)
            withContext(NonCancellable) { runCatching { generation.await() } }
            throw cancelled
        }
    }

    fun cancel() {
        cancellationFlag = true
        val handle = nativeHandle
        if (handle != 0L) LlamaCppNative.nativeCancel(handle)
    }

    fun unload() {
        val handle = nativeHandle
        if (handle != 0L) {
            nativeHandle = 0L
            modelHash = null
            cancellationFlag = true
            LlamaCppNative.nativeRelease(handle)
        }
    }

    override fun close() = unload()

    companion object {
        private const val MAX_PROMPT_CHARS = 4000
        private const val MAX_OUTPUT_TOKENS = 128
        private const val CANCEL_POLL_MS = 50L
    }
}
