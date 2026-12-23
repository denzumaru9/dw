package id.dw.terminal

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DeviceCapabilitiesTest {
    @Test
    fun displayReportContainsOnlyCompatibilityFields() {
        val report = DeviceCapabilities(
            androidApi = 32,
            supportedAbis = listOf("arm64-v8a", "armeabi-v7a"),
            totalMemoryBytes = 4L * 1024L * 1024L * 1024L,
            availableMemoryBytes = 1024L * 1024L * 1024L,
            appHeapClassMb = 256,
            availableAppStorageBytes = 2L * 1024L * 1024L * 1024L,
            cpuCoreCount = 8,
            lowMemory = false
        ).toDisplayText()

        assertTrue(report.contains("Android API: 32"))
        assertTrue(report.contains("arm64-v8a, armeabi-v7a"))
        assertTrue(report.contains("RAM perangkat: 4.00 GB"))
        assertTrue(report.contains("RAM tersedia saat ini: 1.00 GB"))
        assertTrue(report.contains("Batas heap aplikasi: 256 MB"))
        assertTrue(report.contains("Penyimpanan aplikasi tersedia: 2.00 GB"))
        assertTrue(report.contains("Jumlah core CPU: 8"))
        assertTrue(report.contains("Status low-memory Android: tidak"))
        assertFalse(report.contains("serial"))
        assertFalse(report.contains("token"))
        assertFalse(report.contains("location"))
    }

    @Test
    fun emptyAbiListIsReportedAsUnknown() {
        val report = DeviceCapabilities(
            androidApi = 26,
            supportedAbis = emptyList(),
            totalMemoryBytes = 0,
            availableMemoryBytes = 0,
            appHeapClassMb = 0,
            availableAppStorageBytes = 0,
            cpuCoreCount = 1,
            lowMemory = true
        ).toDisplayText()

        assertTrue(report.contains("ABI: tidak diketahui"))
        assertTrue(report.contains("Status low-memory Android: ya"))
    }
}
