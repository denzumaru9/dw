package id.dw.terminal

/**
 * JNI boundary for the pinned llama.cpp CPU runtime.
 * The native library is packaged for arm64-v8a only in this integration stage.
 */
internal object LlamaCppNative {
    init {
        System.loadLibrary("dw_llama_jni")
    }

    external fun nativeLoadModel(path: String, contextSize: Int, threadCount: Int): Boolean
    external fun nativeGenerate(prompt: String, maxTokens: Int, jsonMode: Boolean): String
    external fun nativeResetCancellation()
    external fun nativeCancel()
    external fun nativeRelease()
}
