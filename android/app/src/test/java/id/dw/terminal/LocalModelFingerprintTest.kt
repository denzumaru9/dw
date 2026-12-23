package id.dw.terminal

import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Test

class LocalModelFingerprintTest {
    @Test
    fun calculatesStableSha256ForModelFile() {
        val root = Files.createTempDirectory("dw-model-fingerprint").toFile()
        try {
            val model = File(root, "model.gguf").apply {
                writeBytes(byteArrayOf(0x47, 0x47, 0x55, 0x46))
            }
            assertEquals(
                "b83633aa785344791618f2fddf131b010ea04912a60430760b070bad293f65bd",
                LocalModelFingerprint.sha256(model)
            )
        } finally {
            root.deleteRecursively()
        }
    }
}
