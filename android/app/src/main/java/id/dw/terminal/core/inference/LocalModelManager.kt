package id.dw.terminal.core.inference

import android.content.Context
import android.net.Uri
import id.dw.terminal.DeviceCapabilities
import java.io.File
import java.io.FileOutputStream
import java.io.FileInputStream
import java.io.IOException
import java.nio.file.AtomicMoveNotSupportedException
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest

data class LocalModelInfo(
    val file: File,
    val sizeBytes: Long,
    val sha256: String,
    val preflight: ModelPreflightResult,
    val staged: Boolean = false
)

data class ModelPreflightResult(
    val accepted: Boolean,
    val reason: String,
    val recommendedThreads: Int,
    val contextTokens: Int
)

/**
 * Imports only a user-selected GGUF into app-private storage and performs conservative
 * format/resource preflight. This does not load or execute the model.
 */
class LocalModelManager(private val context: Context) {
    fun importAndPreflight(uri: Uri): LocalModelInfo {
        val modelDir = File(context.filesDir, MODEL_DIRECTORY)
        if (!modelDir.exists() && !modelDir.mkdirs()) throw IOException("Direktori model DW tidak dapat dibuat.")
        if (!modelDir.isDirectory || java.nio.file.Files.isSymbolicLink(modelDir.toPath())) {
            throw IOException("Direktori model DW tidak aman.")
        }

        cleanupStagedImports(modelDir)
        val temporary = File.createTempFile("dw-model-", ".part", modelDir)
        var preserveTemporary = false
        try {
            val digest = MessageDigest.getInstance("SHA-256")
            var total = 0L
            val header = ByteArray(4)
            var headerCount = 0
            val input = context.contentResolver.openInputStream(uri)
                ?: throw IOException("File model tidak dapat dibaca.")
            input.use { source ->
                FileOutputStream(temporary).use { target ->
                    val buffer = ByteArray(DEFAULT_BUFFER_SIZE)
                    while (true) {
                        val count = source.read(buffer)
                        if (count < 0) break
                        total += count
                        if (total > MAX_MODEL_BYTES) throw IOException("Model melebihi batas 700 MiB.")
                        if (headerCount < 4) {
                            val take = minOf(4 - headerCount, count)
                            System.arraycopy(buffer, 0, header, headerCount, take)
                            headerCount += take
                        }
                        digest.update(buffer, 0, count)
                        target.write(buffer, 0, count)
                    }
                    target.fd.sync()
                }
            }
            if (total < MIN_MODEL_BYTES || headerCount != 4 ||
                !header.contentEquals(byteArrayOf(0x47, 0x47, 0x55, 0x46))
            ) {
                throw IOException("File bukan GGUF valid atau ukurannya tidak memenuhi batas minimum.")
            }

            // Validate the staged file before replacing the currently installed model.
            // A low-memory or low-storage import must never destroy a previously usable model.
            val stagedPreflight = preflight(temporary, total)
            if (!stagedPreflight.accepted) throw IOException(stagedPreflight.reason)

            val target = File(modelDir, MODEL_FILE_NAME)
            if (Files.isSymbolicLink(target.toPath())) {
                throw IOException("Target model tidak boleh berupa symbolic link.")
            }
            val hash = digest.digest().toHex()
            preserveTemporary = true
            return LocalModelInfo(
                file = temporary,
                sizeBytes = total,
                sha256 = hash,
                preflight = stagedPreflight,
                staged = true
            )
        } finally {
            if (!preserveTemporary && temporary.exists()) temporary.delete()
        }
    }

    fun commitStagedModel(info: LocalModelInfo): LocalModelInfo {
        require(info.staged) { "Model import is not staged." }
        val modelDirPath = File(context.filesDir, MODEL_DIRECTORY)
        if (!modelDirPath.isDirectory || Files.isSymbolicLink(modelDirPath.toPath())) {
            throw IOException("Direktori model DW tidak aman.")
        }
        val modelDir = modelDirPath.canonicalFile
        val staged = info.file.canonicalFile
        if (Files.isSymbolicLink(info.file.toPath()) || staged.parentFile != modelDir || !staged.isFile) {
            throw IOException("Staged model path is not a private DW model file.")
        }
        if (staged.length() != info.sizeBytes || sha256(staged) != info.sha256) {
            throw IOException("Staged model integrity changed before commit.")
        }
        val target = File(modelDir, MODEL_FILE_NAME)
        if (Files.isSymbolicLink(target.toPath())) {
            throw IOException("Target model tidak boleh berupa symbolic link.")
        }
        try {
            Files.move(
                staged.toPath(),
                target.toPath(),
                StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING
            )
        } catch (_: AtomicMoveNotSupportedException) {
            Files.move(staged.toPath(), target.toPath(), StandardCopyOption.REPLACE_EXISTING)
        }
        return info.copy(file = target, staged = false)
    }

    fun discardStagedModel(info: LocalModelInfo) {
        if (!info.staged) return
        val modelDirPath = File(context.filesDir, MODEL_DIRECTORY)
        if (!modelDirPath.isDirectory || Files.isSymbolicLink(modelDirPath.toPath())) return
        val modelDir = modelDirPath.canonicalFile
        val staged = info.file.canonicalFile
        if (!Files.isSymbolicLink(info.file.toPath()) &&
            staged.parentFile == modelDir &&
            staged.name.startsWith("dw-model-") &&
            staged.name.endsWith(".part")
        ) {
            staged.delete()
        }
    }

    fun existingModel(): LocalModelInfo? {
        val modelDir = File(context.filesDir, MODEL_DIRECTORY)
        if (!modelDir.isDirectory || Files.isSymbolicLink(modelDir.toPath())) return null
        cleanupStagedImports(modelDir)
        val model = File(modelDir, MODEL_FILE_NAME)
        if (!model.isFile || Files.isSymbolicLink(model.toPath()) ||
            model.canonicalFile.parentFile != modelDir.canonicalFile
        ) return null
        val hash = sha256(model)
        return LocalModelInfo(model, model.length(), hash, preflight(model))
    }

    private fun cleanupStagedImports(modelDir: File) {
        val cutoff = System.currentTimeMillis() - STAGED_IMPORT_RETENTION_MS
        modelDir.listFiles()
            ?.filter { it.name.startsWith("dw-model-") && it.name.endsWith(".part") && it.lastModified() < cutoff }
            ?.forEach { it.delete() }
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
        return digest.digest().toHex()
    }

    fun preflight(modelFile: File, modelBytes: Long = modelFile.length()): ModelPreflightResult {
        val device = DeviceCapabilities.capture(context)
        val requiredRam = modelBytes + MIN_RUNTIME_HEADROOM_BYTES
        // The candidate file is already staged (or already installed) when preflight runs.
        // Require safe free-space headroom, not a second copy of the same model.
        val requiredStorage = MIN_STORAGE_HEADROOM_BYTES
        val reason = when {
            device.androidApi < 26 -> "Android API terlalu lama."
            device.supportedAbis.none { it == "arm64-v8a" } -> "Model runtime DW memerlukan ABI arm64-v8a."
            device.lowMemory -> "Android sedang berada dalam kondisi low-memory."
            device.appHeapClassMb < 192 -> "Batas heap aplikasi terlalu kecil untuk profil model ini."
            modelBytes !in MIN_MODEL_BYTES..MAX_MODEL_BYTES -> "Ukuran model di luar profil yang didukung."
            device.availableMemoryBytes < requiredRam -> "RAM tersedia belum cukup; model tidak akan dimuat."
            device.availableAppStorageBytes < requiredStorage -> "Penyimpanan kosong belum cukup."
            !modelFile.isFile || modelFile.length() != modelBytes || !hasGgufMagic(modelFile) -> "File model tidak lengkap atau bukan GGUF."
            else -> ""
        }
        return ModelPreflightResult(
            accepted = reason.isEmpty(),
            reason = reason.ifEmpty { "Preflight sumber daya lulus; model siap dimuat." },
            recommendedThreads = minOf(device.cpuCoreCount, MAX_CPU_THREADS).coerceAtLeast(1),
            contextTokens = DEFAULT_CONTEXT_TOKENS
        )
    }

    private fun hasGgufMagic(file: File): Boolean = runCatching {
        FileInputStream(file).use { input ->
            val header = ByteArray(4)
            var offset = 0
            while (offset < header.size) {
                val count = input.read(header, offset, header.size - offset)
                if (count <= 0) return@use false
                offset += count
            }
            header.contentEquals(byteArrayOf(0x47, 0x47, 0x55, 0x46))
        }
    }.getOrDefault(false)

    companion object {
        const val MODEL_DIRECTORY = "models"
        const val MODEL_FILE_NAME = "dw-local.gguf"
        const val MIN_MODEL_BYTES = 16L * 1024L * 1024L
        const val MAX_MODEL_BYTES = 700L * 1024L * 1024L
        private const val MIN_RUNTIME_HEADROOM_BYTES = 256L * 1024L * 1024L
        private const val MIN_STORAGE_HEADROOM_BYTES = 96L * 1024L * 1024L
        private const val MAX_CPU_THREADS = 4
        private const val DEFAULT_CONTEXT_TOKENS = 2048
        private const val STAGED_IMPORT_RETENTION_MS = 24L * 60L * 60L * 1000L
    }
}

private fun ByteArray.toHex(): String =
    joinToString("") { "%02x".format(it.toInt() and 0xff) }
