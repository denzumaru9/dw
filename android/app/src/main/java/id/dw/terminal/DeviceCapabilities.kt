package id.dw.terminal

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.StatFs
import java.util.Locale

/**
 * Read-only, non-identifying device facts used to assess local inference compatibility.
 * Nothing in this snapshot is uploaded or persisted.
 */
data class DeviceCapabilities(
    val androidApi: Int,
    val supportedAbis: List<String>,
    val totalMemoryBytes: Long,
    val availableMemoryBytes: Long,
    val appHeapClassMb: Int,
    val availableAppStorageBytes: Long,
    val cpuCoreCount: Int,
    val lowMemory: Boolean
) {
    fun toDisplayText(): String = buildString {
        appendLine("Android API: $androidApi")
        appendLine("ABI: ${supportedAbis.joinToString().ifBlank { "tidak diketahui" }}")
        appendLine("RAM perangkat: ${formatBytes(totalMemoryBytes)}")
        appendLine("RAM tersedia saat ini: ${formatBytes(availableMemoryBytes)}")
        appendLine("Batas heap aplikasi: ${appHeapClassMb} MB")
        appendLine("Penyimpanan aplikasi tersedia: ${formatBytes(availableAppStorageBytes)}")
        appendLine("Jumlah core CPU: $cpuCoreCount")
        append("Status low-memory Android: ${if (lowMemory) "ya" else "tidak"}")
    }

    companion object {
        fun capture(context: Context): DeviceCapabilities {
            val activityManager = context.getSystemService(ActivityManager::class.java)
                ?: throw IllegalStateException("Android ActivityManager is unavailable.")
            val memory = ActivityManager.MemoryInfo()
            activityManager.getMemoryInfo(memory)
            val storage = StatFs(context.filesDir.absolutePath)

            return DeviceCapabilities(
                androidApi = Build.VERSION.SDK_INT,
                supportedAbis = Build.SUPPORTED_ABIS.toList(),
                totalMemoryBytes = memory.totalMem.coerceAtLeast(0L),
                availableMemoryBytes = memory.availMem.coerceAtLeast(0L),
                appHeapClassMb = activityManager.memoryClass.coerceAtLeast(0),
                availableAppStorageBytes = storage.availableBytes.coerceAtLeast(0L),
                cpuCoreCount = Runtime.getRuntime().availableProcessors().coerceAtLeast(1),
                lowMemory = memory.lowMemory
            )
        }

        private fun formatBytes(bytes: Long): String {
            if (bytes < 0) return "tidak diketahui"
            val mib = bytes / (1024.0 * 1024.0)
            return if (mib >= 1024.0) {
                String.format(Locale.ROOT, "%.2f GB", mib / 1024.0)
            } else {
                String.format(Locale.ROOT, "%.0f MB", mib)
            }
        }
    }
}
