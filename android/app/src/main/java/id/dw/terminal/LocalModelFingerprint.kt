package id.dw.terminal

import java.io.File
import java.io.FileInputStream
import java.security.MessageDigest
import java.util.Locale

/** Computes a reproducible model-file digest for owner-side provenance checks. */
internal object LocalModelFingerprint {
    fun sha256(modelFile: File): String {
        require(modelFile.isFile && modelFile.length() >= 4L) {
            "File model tidak tersedia untuk pemeriksaan SHA-256."
        }
        val digest = MessageDigest.getInstance("SHA-256")
        FileInputStream(modelFile).use { input ->
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                if (count > 0) digest.update(buffer, 0, count)
            }
        }
        return digest.digest().joinToString("") { byte ->
            "%02x".format(Locale.ROOT, byte.toInt() and 0xff)
        }
    }
}
