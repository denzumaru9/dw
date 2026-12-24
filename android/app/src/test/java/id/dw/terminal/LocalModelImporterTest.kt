package id.dw.terminal

import java.io.ByteArrayInputStream
import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class LocalModelImporterTest {
    @Test
    fun importsOwnerSelectedGgufIntoPrivateDirectory() {
        val root = Files.createTempDirectory("dw-model-import").toFile()
        try {
            val result = LocalModelImporter.importModel(
                ByteArrayInputStream(byteArrayOf(0x47, 0x47, 0x55, 0x46, 1, 2, 3)),
                "owner model.GGUF",
                root,
                reserveBytes = 0L,
                availableBytes = 1024L
            )
            assertEquals("owner_model.gguf", result.name)
            assertEquals(byteArrayOf(0x47, 0x47, 0x55, 0x46, 1, 2, 3).toList(), result.readBytes().toList())
            assertEquals(root.canonicalFile, result.parentFile)
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun neverOverwritesAnExistingModel() {
        val root = Files.createTempDirectory("dw-model-import-collision").toFile()
        try {
            File(root, "model.gguf").writeBytes(byteArrayOf(9))
            val imported = LocalModelImporter.importModel(
                ByteArrayInputStream(byteArrayOf(0x47, 0x47, 0x55, 0x46, 1, 2)),
                "model.gguf",
                root,
                reserveBytes = 0L,
                availableBytes = 1024L
            )
            assertEquals("model-1.gguf", imported.name)
            assertEquals(9, File(root, "model.gguf").readBytes()[0].toInt())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsWrongExtensionAndPathLikeNames() {
        val root = Files.createTempDirectory("dw-model-import-name").toFile()
        try {
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(ByteArrayInputStream(byteArrayOf(1)), "model.bin", root, availableBytes = 1024L)
            }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(ByteArrayInputStream(byteArrayOf(1)), "../.gguf", root, availableBytes = 1024L)
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsNonGgufContentBeforeImport() {
        val root = Files.createTempDirectory("dw-model-import-signature").toFile()
        try {
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(
                    ByteArrayInputStream(byteArrayOf(1, 2, 3, 4)),
                    "invalid.gguf",
                    root,
                    reserveBytes = 0L,
                    availableBytes = 1024L
                )
            }
            assertTrue(root.listFiles().orEmpty().isEmpty())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsEmptyAndOversizedStreamsAndCleansTemporaryFiles() {
        val root = Files.createTempDirectory("dw-model-import-size").toFile()
        try {
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(ByteArrayInputStream(byteArrayOf()), "empty.gguf", root, reserveBytes = 0L, availableBytes = 1024L)
            }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(
                    ByteArrayInputStream(byteArrayOf(0x47, 0x47, 0x55, 0x46, 1)),
                    "large.gguf",
                    root,
                    maxBytes = 4L,
                    reserveBytes = 0L,
                    availableBytes = 1024L
                )
            }
            assertTrue(root.listFiles().orEmpty().isEmpty())
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun preservesFreeSpaceReserve() {
        val root = Files.createTempDirectory("dw-model-import-reserve").toFile()
        try {
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelImporter.importModel(
                    ByteArrayInputStream(byteArrayOf(1)),
                    "model.gguf",
                    root,
                    maxBytes = 100L,
                    reserveBytes = 64L,
                    availableBytes = 64L
                )
            }
            assertFalse(File(root, "model.gguf").exists())
        } finally {
            root.deleteRecursively()
        }
    }
    @Test
    fun defaultImportLimitAcceptsTheRecommended491MbModel() {
        assertTrue(LocalModelImporter.MAX_MODEL_BYTES >= 491L * 1024L * 1024L)
    }

}
