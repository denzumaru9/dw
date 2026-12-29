package id.dw.terminal.core.inference

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import java.io.File
import java.io.FileInputStream
import java.nio.file.Files
import java.security.MessageDigest

/** Called synchronously on the native generation thread for tokens and native stage events. */
internal interface NativeTokenListener {
    fun onToken(token: String)
    fun onNativeEvent(event: String)
}

/** JNI bindings to the pinned llama.cpp CPU runtime. */
internal object LlamaCppNative {
    val isLibraryLoaded: Boolean = runCatching {
        System.loadLibrary("dw_llama_jni")
    }.isSuccess

    @JvmStatic external fun nativeLoadModel(path: String, contextTokens: Int, threads: Int): Long
    @JvmStatic external fun nativeGenerate(handle: Long, prompt: String, maxOutputTokens: Int, listener: NativeTokenListener): String
    @JvmStatic external fun nativeResetCancellation(handle: Long)
    @JvmStatic external fun nativeCancel(handle: Long)
    @JvmStatic external fun nativeRelease(handle: Long)
}

/** Single-session, CPU-only GGUF provider. No network or external provider fallback exists. */
class LlamaCppInferenceProvider(private val appFilesDir: File) : LocalInferenceProvider, AutoCloseable {
    @Volatile private var nativeHandle: Long = 0L
    @Volatile private var modelHash: String? = null
    @Volatile private var cancellationFlag: Boolean = false
    @Volatile private var closed: Boolean = false
    private val generationMutex = Mutex()

    override val isAvailable: Boolean
        get() = nativeHandle != 0L && LlamaCppNative.isLibraryLoaded

    val isNativeRuntimeAvailable: Boolean
        get() = LlamaCppNative.isLibraryLoaded

    override val loadedModelSha256: String?
        get() = modelHash

    suspend fun loadModel(info: LocalModelInfo) = withContext(Dispatchers.IO) {
        generationMutex.withLock {
        check(!closed) { "Local inference provider is closed." }
        require(info.preflight.accepted) { info.preflight.reason }
        check(LlamaCppNative.isLibraryLoaded) {
            "Native llama.cpp library is unavailable for this device ABI."
        }
        val modelFile = info.file.canonicalFile
        val expectedDirectory = File(appFilesDir, LocalModelManager.MODEL_DIRECTORY).canonicalFile
        check(!Files.isSymbolicLink(info.file.toPath())) { "Symbolic-link model files are not accepted." }
        check(modelFile.parentFile == expectedDirectory && modelFile.isFile) {
            "GGUF model must be stored in DW's private model directory."
        }
        check(modelFile.length() == info.sizeBytes && info.sha256.matches(SHA256_PATTERN)) {
            "GGUF model size or digest metadata is invalid."
        }
        check(sha256(modelFile) == info.sha256) { "GGUF model integrity verification failed." }
        unload()
        val loaded = LlamaCppNative.nativeLoadModel(
            modelFile.canonicalPath,
            info.preflight.contextTokens,
            info.preflight.recommendedThreads
        )
        check(loaded != 0L) { "llama.cpp did not return a valid model session." }
        if (closed) {
            LlamaCppNative.nativeRelease(loaded)
            throw CancellationException("Local inference provider closed while loading the model.")
        }
        nativeHandle = loaded
        modelHash = info.sha256
        // Close may race between the pre-publication check and handle assignment.
        // Re-check after publication so a late load can never resurrect a closed provider.
        if (closed) {
            if (nativeHandle == loaded) nativeHandle = 0L
            modelHash = null
            LlamaCppNative.nativeRelease(loaded)
            throw CancellationException("Local inference provider closed while publishing the model.")
        }
        }
    }

    override suspend fun generate(
        prompt: String,
        maxOutputTokens: Int,
        cancellationRequested: () -> Boolean,
        onLifecycleEvent: (String) -> Unit,
        onToken: (String) -> Unit
    ): String = generationMutex.withLock {
        check(!closed) { "Local inference provider is closed." }
        coroutineScope {
        require(prompt.isNotBlank() && prompt.length <= MAX_PROMPT_CHARS)
        require(maxOutputTokens in 1..MAX_OUTPUT_TOKENS)
        cancellationFlag = false
        val handle = nativeHandle
        check(handle != 0L) { "Local GGUF model is not loaded." }
        onLifecycleEvent("INFERENCE_GATE_ACQUIRED")
        if (cancellationRequested()) throw CancellationException("Local generation was cancelled.")

        onLifecycleEvent("NATIVE_CANCEL_RESET_START")
        LlamaCppNative.nativeResetCancellation(handle)
        onLifecycleEvent("NATIVE_CANCEL_RESET_COMPLETE")
        if (cancellationRequested() || cancellationFlag) {
            LlamaCppNative.nativeCancel(handle)
            throw CancellationException("Local generation was cancelled before native execution.")
        }
        val startedAt = System.nanoTime()
        var firstNativeTokenSeen = false
        val publishToken = onToken
        val generation = async(Dispatchers.IO) {
            onLifecycleEvent("JNI_CALL_ENTERING")
            LlamaCppNative.nativeGenerate(
                handle,
                prompt,
                maxOutputTokens,
                object : NativeTokenListener {
                    override fun onToken(token: String) {
                        if (!firstNativeTokenSeen) {
                            firstNativeTokenSeen = true
                            onLifecycleEvent("NATIVE_FIRST_TOKEN")
                        }
                        publishToken(token)
                    }

                    override fun onNativeEvent(event: String) {
                        onLifecycleEvent(event)
                    }
                }
            )
        }
        var timedOut = false
        try {
            while (!generation.isCompleted) {
                if (cancellationRequested() || cancellationFlag) {
                    LlamaCppNative.nativeCancel(handle)
                } else if (System.nanoTime() - startedAt >= GENERATION_TIMEOUT_NANOS) {
                    timedOut = true
                    cancellationFlag = true
                    LlamaCppNative.nativeCancel(handle)
                }
                delay(CANCEL_POLL_MS)
            }
            val output = generation.await()
            onLifecycleEvent("JNI_CALL_RETURNED duration_ms=${(System.nanoTime() - startedAt) / 1_000_000L}")
            if (cancellationRequested() || cancellationFlag) {
                if (timedOut) throw IllegalStateException("Inferensi lokal melewati batas 1200 detik; native selesai setelah sinyal stop. Task ditandai gagal, bukan dibiarkan RUNNING.")
                throw CancellationException("Local generation was cancelled.")
            }
            check(output.isNotBlank()) { "llama.cpp selesai tetapi tidak menghasilkan teks; respons kosong ditolak." }
            output
        } catch (cancelled: CancellationException) {
            onLifecycleEvent("JNI_CALL_CANCELLED")
            LlamaCppNative.nativeCancel(handle)
            withContext(NonCancellable) { runCatching { generation.await() } }
            throw cancelled
        } catch (error: Exception) {
            val safeReason = error.message
                ?.replace(Regex("[\\r\\n\\t]+"), " ")
                ?.take(160)
                ?.takeIf { it.isNotBlank() }
            onLifecycleEvent(
                "JNI_CALL_FAILED type=${error::class.java.simpleName}" +
                    (safeReason?.let { " reason=$it" } ?: "")
            )
            throw error
        }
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

    override fun close() {
        closed = true
        unload()
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(file).use { input ->
            val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it.toInt() and 0xff) }
    }

    companion object {
        private val SHA256_PATTERN = Regex("[0-9a-f]{64}")
        private const val MAX_PROMPT_CHARS = 4000
        private const val MAX_OUTPUT_TOKENS = 128
        private const val CANCEL_POLL_MS = 50L
        private const val GENERATION_TIMEOUT_NANOS = 1200L * 1_000_000_000L
    }
}
