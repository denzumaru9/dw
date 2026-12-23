package id.dw.terminal

import java.io.File
import java.nio.file.Files
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Test

class LocalModelFilePolicyTest {
    @Test
    fun acceptsNonEmptyGgufDirectlyInsidePrivateModelDirectory() {
        val root = Files.createTempDirectory("dw-model-policy").toFile()
        try {
            val model = File(root, "local-model.GGUF")
            model.writeBytes(byteArrayOf(0x47, 0x47, 0x55, 0x46, 1, 2, 3))
            assertEquals(model.canonicalFile, LocalModelFilePolicy.validate(model, root))
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsFilesOutsidePrivateModelDirectory() {
        val root = Files.createTempDirectory("dw-model-root").toFile()
        val outside = Files.createTempDirectory("dw-model-outside").toFile()
        try {
            val model = File(outside, "model.gguf")
            model.writeBytes(byteArrayOf(1))
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(model, root)
            }
        } finally {
            root.deleteRecursively()
            outside.deleteRecursively()
        }
    }

    @Test
    fun rejectsNestedFiles() {
        val root = Files.createTempDirectory("dw-model-nested").toFile()
        try {
            val nested = File(root, "nested").apply { mkdirs() }
            val model = File(nested, "model.gguf")
            model.writeBytes(byteArrayOf(1))
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(model, root)
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsWrongExtensionAndEmptyFiles() {
        val root = Files.createTempDirectory("dw-model-invalid").toFile()
        try {
            val wrongExtension = File(root, "model.bin").apply { writeBytes(byteArrayOf(1)) }
            val empty = File(root, "empty.gguf").apply { writeBytes(byteArrayOf()) }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(wrongExtension, root)
            }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(empty, root)
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsFilesWithoutGgufSignature() {
        val root = Files.createTempDirectory("dw-model-invalid-signature").toFile()
        try {
            val model = File(root, "not-really-a-model.gguf").apply { writeBytes(byteArrayOf(1, 2, 3, 4)) }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(model, root)
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsDirectoriesNamedGguf() {
        val root = Files.createTempDirectory("dw-model-directory").toFile()
        try {
            val directory = File(root, "not-a-model.gguf").apply { mkdirs() }
            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(directory, root)
            }
        } finally {
            root.deleteRecursively()
        }
    }

    @Test
    fun rejectsSymbolicLinksThatEscapePrivateModelDirectory() {
        val root = Files.createTempDirectory("dw-model-symlink-root").toFile()
        val outside = Files.createTempDirectory("dw-model-symlink-outside").toFile()
        try {
            val target = File(outside, "external.gguf").apply { writeBytes(byteArrayOf(1, 2, 3)) }
            val link = File(root, "linked-model.gguf")
            Files.createSymbolicLink(link.toPath(), target.toPath())

            assertThrows(IllegalArgumentException::class.java) {
                LocalModelFilePolicy.validate(link, root)
            }
        } finally {
            root.deleteRecursively()
            outside.deleteRecursively()
        }
    }
}
