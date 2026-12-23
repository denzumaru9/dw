package id.dw.terminal

import java.io.Closeable
import java.io.File

/**
 * On-device inference boundary. Implementations must not use network or hosted fallbacks.
 */
interface LocalInferenceEngine : Closeable {
    suspend fun loadModel(modelFile: File)
    suspend fun generate(prompt: String, maxTokens: Int = 64): String
    suspend fun generateStructured(prompt: String, maxTokens: Int = 64): String
    fun cancel()
}
