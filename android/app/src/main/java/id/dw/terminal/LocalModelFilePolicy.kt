package id.dw.terminal

import java.io.File

/**
 * Validates an explicitly selected model without opening it or loading native code.
 * Model files must be direct children of the app-private models directory.
 */
internal object LocalModelFilePolicy {
    fun validate(modelFile: File, modelDirectory: File): File {
        val canonicalDirectory = modelDirectory.canonicalFile
        val canonicalModel = modelFile.canonicalFile
        require(canonicalModel.parentFile == canonicalDirectory) {
            "Model harus berada langsung di direktori privat aplikasi files/models."
        }
        require(canonicalModel.isFile && canonicalModel.extension.equals("gguf", ignoreCase = true)) {
            "Pilih file GGUF lokal yang valid."
        }
        require(canonicalModel.length() > 0L) { "File model kosong." }
        return canonicalModel
    }
}
