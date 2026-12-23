package id.dw.terminal

import java.io.File

/**
 * Conservative pre-load guard for the CPU-only Android baseline.
 * The estimate is a safety heuristic, not a guarantee that a model will run.
 */
internal object LocalModelLoadPolicy {
    const val MINIMUM_FREE_MEMORY_BYTES = 256L * 1024L * 1024L
    const val MODEL_MEMORY_MULTIPLIER_NUMERATOR = 5L
    const val MODEL_MEMORY_MULTIPLIER_DENOMINATOR = 2L

    fun validate(modelFile: File, device: DeviceCapabilities) {
        require(device.androidApi >= 26) { "Runtime lokal memerlukan Android API 26 atau lebih baru." }
        require("arm64-v8a" in device.supportedAbis) {
            "Runtime lokal saat ini hanya tersedia untuk perangkat arm64-v8a."
        }
        require(!device.lowMemory) {
            "Android sedang menandai perangkat dalam kondisi low-memory. Lepaskan aplikasi lain lalu coba lagi."
        }
        val modelBytes = modelFile.length()
        require(modelBytes > 0L) { "File model kosong." }
        val maximumEstimableModelBytes =
            (Long.MAX_VALUE - MINIMUM_FREE_MEMORY_BYTES) /
                MODEL_MEMORY_MULTIPLIER_NUMERATOR * MODEL_MEMORY_MULTIPLIER_DENOMINATOR
        require(modelBytes <= maximumEstimableModelBytes) {
            "Ukuran model terlalu besar untuk dihitung dengan aman."
        }
        val estimatedWorkingSet = modelBytes * MODEL_MEMORY_MULTIPLIER_NUMERATOR /
            MODEL_MEMORY_MULTIPLIER_DENOMINATOR + MINIMUM_FREE_MEMORY_BYTES
        require(device.availableMemoryBytes >= estimatedWorkingSet) {
            "RAM tersedia belum mencukupi untuk perkiraan beban model ini. " +
                "Perkiraan minimum: ${estimatedWorkingSet / (1024L * 1024L)} MB; " +
                "tersedia: ${device.availableMemoryBytes / (1024L * 1024L)} MB. " +
                "Ini hanya estimasi konservatif, bukan jaminan kompatibilitas."
        }
    }
}
