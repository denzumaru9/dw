package id.dw.terminal

import java.io.File
import java.nio.file.Files
import java.io.RandomAccessFile
import org.junit.Assert.assertThrows
import org.junit.Test

class LocalModelLoadPolicyTest {
    private fun device(
        api: Int = 31,
        abis: List<String> = listOf("arm64-v8a"),
        available: Long = 2L * 1024L * 1024L * 1024L,
        lowMemory: Boolean = false
    ) = DeviceCapabilities(
        androidApi = api,
        supportedAbis = abis,
        totalMemoryBytes = 4L * 1024L * 1024L * 1024L,
        availableMemoryBytes = available,
        appHeapClassMb = 256,
        availableAppStorageBytes = 500L * 1024L * 1024L,
        cpuCoreCount = 8,
        lowMemory = lowMemory
    )

    @Test
    fun rejectsUnsupportedApiAndAbi() {
        val root = Files.createTempDirectory("dw-load-policy-platform").toFile()
        try {
            val model = File(root, "model.gguf").apply { writeBytes(byteArrayOf(1)) }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelLoadPolicy.validate(model, device(api = 25))
            }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelLoadPolicy.validate(model, device(abis = listOf("armeabi-v7a")))
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun acceptsModelWhenConservativeMemoryHeadroomIsAvailable() {
        val root = Files.createTempDirectory("dw-load-policy-accepted").toFile()
        try {
            val model = File(root, "model.gguf").apply { writeBytes(byteArrayOf(1, 2, 3)) }
            LocalModelLoadPolicy.validate(model, device())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsLowMemoryAndInsufficientHeadroom() {
        val root = Files.createTempDirectory("dw-load-policy-memory").toFile()
        try {
            val model = File(root, "model.gguf")
            RandomAccessFile(model, "rw").use { it.setLength(400L * 1024L * 1024L) }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelLoadPolicy.validate(model, device(lowMemory = true))
            }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelLoadPolicy.validate(model, device(available = 512L * 1024L * 1024L))
            }
        } finally {
            root.deleteRecursively()
        }
    }
}
