package id.dw.terminal.core.operational

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.Debug
import android.os.PowerManager
import android.os.Process

/** Bounded, privacy-safe Android process/device resource sample. No user content is collected. */
data class AndroidResourceSnapshot(
    val capturedAt: Long,
    val appHeapUsedBytes: Long,
    val appHeapMaxBytes: Long,
    val appPssKb: Long,
    val availableDeviceMemoryBytes: Long,
    val totalDeviceMemoryBytes: Long,
    val lowMemory: Boolean,
    val thermalStatus: Int,
    val processCpuTimeMs: Long
) {
    init {
        require(capturedAt > 0)
        require(appHeapUsedBytes >= 0 && appHeapMaxBytes > 0 && appHeapUsedBytes <= appHeapMaxBytes)
        require(appPssKb >= 0 && availableDeviceMemoryBytes >= 0 && totalDeviceMemoryBytes > 0)
        require(availableDeviceMemoryBytes <= totalDeviceMemoryBytes)
        require(thermalStatus in -1..6 && processCpuTimeMs >= 0)
    }

    fun render(): String = buildString {
        append("ANDROID RESOURCE SNAPSHOT\n")
        append("app_heap_used_bytes=").append(appHeapUsedBytes).append('\n')
        append("app_heap_max_bytes=").append(appHeapMaxBytes).append('\n')
        append("app_pss_kb=").append(appPssKb).append('\n')
        append("device_memory_available_bytes=").append(availableDeviceMemoryBytes).append('\n')
        append("device_memory_total_bytes=").append(totalDeviceMemoryBytes).append('\n')
        append("low_memory=").append(lowMemory).append('\n')
        append("thermal_status=").append(thermalStatus).append(" (-1=unavailable)\n")
        append("process_cpu_time_ms=").append(processCpuTimeMs).append('\n')
        append("captured_at=").append(capturedAt)
    }
}

class AndroidResourceMonitor(context: Context) {
    private val appContext = context.applicationContext

    fun capture(): AndroidResourceSnapshot {
        val runtime = Runtime.getRuntime()
        val activityManager = appContext.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
        val memory = ActivityManager.MemoryInfo().also(activityManager::getMemoryInfo)
        val thermal = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            (appContext.getSystemService(Context.POWER_SERVICE) as? PowerManager)?.currentThermalStatus ?: -1
        } else -1
        val max = runtime.maxMemory().coerceAtLeast(1L)
        return AndroidResourceSnapshot(
            capturedAt = System.currentTimeMillis(),
            appHeapUsedBytes = (runtime.totalMemory() - runtime.freeMemory()).coerceAtLeast(0L).coerceAtMost(max),
            appHeapMaxBytes = max,
            appPssKb = Debug.getPss().toLong().coerceAtLeast(0L),
            availableDeviceMemoryBytes = memory.availMem.coerceAtLeast(0L).coerceAtMost(memory.totalMem),
            totalDeviceMemoryBytes = memory.totalMem.coerceAtLeast(1L),
            lowMemory = memory.lowMemory,
            thermalStatus = thermal,
            processCpuTimeMs = Process.getElapsedCpuTime().coerceAtLeast(0L)
        )
    }
}
