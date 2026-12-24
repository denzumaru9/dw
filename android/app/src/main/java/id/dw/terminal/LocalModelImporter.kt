package id.dw.terminal

import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.LinkOption
import java.nio.file.StandardCopyOption
import java.util.UUID
import kotlin.math.min

/**
 * Copies an owner-selected GGUF into app-private storage without granting broad
 * storage access. The source stream is never retained and no network is used.
 */
internal object LocalModelImporter {
    const val MAX_MODEL_BYTES = 768L * 1024L * 1024L
    const val RESERVED_STORAGE_BYTES = 64L * 1024L * 1024L

    @Synchronized
    fun importModel(
        source: InputStream,
        displayName: String,
        modelDirectory: File,
        maxBytes: Long = MAX_MODEL_BYTES,
        reserveBytes: Long = RESERVED_STORAGE_BYTES,
        availableBytes: Long? = null
    ): File {
        require(maxBytes > 0L && reserveBytes >= 0L) {
            "Batas penyimpanan model tidak valid."
        }
        val directory = modelDirectory.canonicalFile
        if (!directory.exists() && !directory.mkdirs()) {
            throw IllegalStateException("Direktori model lokal tidak dapat dibuat.")
        }
        require(directory.isDirectory) { "Lokasi model lokal bukan direktori." }

        val leafName = displayName.substringAfterLast('/').substringAfterLast('\\')
        require(leafName.endsWith(".gguf", ignoreCase = true)) {
            "Pilih file dengan ekstensi .gguf."
        }
        val stem = leafName.dropLast(5)
            .replace(Regex("[^A-Za-z0-9._-]"), "_")
            .take(96)
            .trim('.', '_')
        require(stem.isNotBlank()) { "Nama file model tidak valid." }

        val currentAvailableBytes = availableBytes ?: directory.usableSpace
        require(currentAvailableBytes >= 0L) { "Ruang penyimpanan model tidak dapat diperiksa." }
        val storageAllowance = currentAvailableBytes - reserveBytes
        val byteLimit = min(maxBytes, storageAllowance)
        require(byteLimit > 0L) { "Penyimpanan kosong tidak mencukupi untuk mengimpor model." }

        val temporary = File(directory, ".dw-model-${UUID.randomUUID()}.part")
        var imported: File? = null
        var reservedDestination: File? = null
        try {
            var copied = 0L
            FileOutputStream(temporary).use { output ->
                val header = ByteArray(4)
                var headerBytes = 0
                while (headerBytes < header.size) {
                    val count = source.read(header, headerBytes, header.size - headerBytes)
                    require(count > 0) { "File terlalu kecil untuk menjadi model GGUF." }
                    headerBytes += count
                }
                require(header.contentEquals(byteArrayOf(0x47, 0x47, 0x55, 0x46))) {
                    "File tidak memiliki signature GGUF yang valid."
                }
                require(byteLimit >= header.size.toLong()) {
                    "File model melewati batas ukuran atau ruang penyimpanan yang tersedia."
                }
                output.write(header)
                copied = header.size.toLong()

                val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                while (true) {
                    val count = source.read(buffer)
                    if (count < 0) break
                    if (count == 0) continue
                    require(copied <= byteLimit - count) {
                        "File model melewati batas ukuran atau ruang penyimpanan yang tersedia."
                    }
                    output.write(buffer, 0, count)
                    copied += count
                }
                output.flush()
                output.fd.sync()
            }

            var suffix = 0
            while (true) {
                val candidateName = if (suffix == 0) "$stem.gguf" else "$stem-$suffix.gguf"
                val candidate = File(directory, candidateName)
                if (!candidate.createNewFile()) {
                    suffix += 1
                    continue
                }
                reservedDestination = candidate
                try {
                    try {
                        Files.move(
                            temporary.toPath(),
                            candidate.toPath(),
                            StandardCopyOption.ATOMIC_MOVE,
                            StandardCopyOption.REPLACE_EXISTING
                        )
                    } catch (_: AtomicMoveNotSupportedException) {
                        Files.move(
                            temporary.toPath(),
                            candidate.toPath(),
                            StandardCopyOption.REPLACE_EXISTING
                        )
                    }
                    imported = candidate
                    reservedDestination = null
                    break
                } catch (error: Exception) {
                    candidate.delete()
                    reservedDestination = null
                    throw error
                }
            }

            return LocalModelFilePolicy.validate(imported!!, directory)
        } catch (error: Exception) {
            imported?.delete()
            reservedDestination?.delete()
            throw error
        } finally {
            temporary.delete()
        }
    }
}
