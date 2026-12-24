package id.dw.terminal

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LocalModelSelectionStoreTest {
    @Test
    fun acceptsOnlyPlainGgufFileNames() {
        assertTrue(LocalModelSelectionStore.isSafeModelFileName("dw-model.gguf"))
        assertTrue(LocalModelSelectionStore.isSafeModelFileName("Qwen2.5-Coder-3B.GGUF"))
    }

    @Test
    fun rejectsPathsAndInvalidNames() {
        listOf(
            "",
            "model.bin",
            "../model.gguf",
            "folder/model.gguf",
            "folder\\\\model.gguf",
            ".",
            "..",
            "bad\u0000name.gguf"
        ).forEach { assertFalse("Unexpectedly accepted: $it", LocalModelSelectionStore.isSafeModelFileName(it)) }
    }
}
