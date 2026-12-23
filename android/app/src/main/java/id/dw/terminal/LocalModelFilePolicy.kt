package id.dw.terminal

import java.io.File
import java.io.FileInputStream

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
        require(canonicalModel.length() >= 4L) { "Header file model GGUF tidak valid." }
        val header = ByteArray(4)
        FileInputStream(canonicalModel).use { input ->
            var offset = 0
            while (offset < header.size) {
                val count = input.read(header, offset, header.size - offset)
                require(count > 0) { "Header file model GGUF tidak lengkap." }
                offset += count
            }
        }
        require(header.contentEquals(byteArrayOf(0x47, 0x47, 0x55, 0x46))) {
            "File tidak memiliki signature GGUF yang valid."
        }
        return canonicalModel
    }
}
