package id.dw.terminal.core.operational

import org.junit.Assert.*
import org.junit.Test

class AndroidResourceSnapshotTest {
    @Test fun rendersOnlyBoundedResourceMetadata() {
        val snapshot = AndroidResourceSnapshot(100, 10, 100, 20, 500, 1000, false, -1, 30)
        val output = snapshot.render()
        assertTrue(output.contains("app_heap_used_bytes=10"))
        assertTrue(output.contains("device_memory_available_bytes=500"))
        assertFalse(output.contains("token"))
        assertFalse(output.contains("conversation"))
    }

    @Test fun rejectsImpossibleResourceSamples() {
        assertFalse(runCatching { AndroidResourceSnapshot(100, 101, 100, 1, 10, 100, false, 0, 1) }.isSuccess)
        assertFalse(runCatching { AndroidResourceSnapshot(100, 1, 100, 1, 101, 100, false, 0, 1) }.isSuccess)
        assertFalse(runCatching { AndroidResourceSnapshot(100, 1, 100, 1, 10, 100, false, 7, 1) }.isSuccess)
    }
}
