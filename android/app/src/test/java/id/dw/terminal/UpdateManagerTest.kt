package id.dw.terminal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.MessageDigest

class UpdateManagerTest {
    @Test
    fun acceptsOnlyHttpsUrlsOnExplicitGitHubHosts() {
        assertTrue(UpdateManager.isTrustedDownloadUrl("https://api.github.com/repos/denzumaru9/dw/releases/latest"))
        assertTrue(UpdateManager.isTrustedDownloadUrl("https://github.com/denzumaru9/dw/releases/download/v1/DW.apk"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("http://github.com/denzumaru9/dw/releases/latest"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://github.com.evil.example/DW.apk"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://example.com/DW.apk"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://user@github.com/DW.apk"))
    }

    @Test
    fun rejectsUnsafeApkAssetNames() {
        assertTrue(UpdateManager.isSafeApkAssetName("DW-Terminal-0.2.0.apk"))
        assertFalse(UpdateManager.isSafeApkAssetName("../DW.apk"))
        assertFalse(UpdateManager.isSafeApkAssetName("DW.apk?download=1"))
        assertFalse(UpdateManager.isSafeApkAssetName("DW.zip"))
    }

    @Test
    fun computesSha256HexDeterministically() {
        val digestBytes = MessageDigest.getInstance("SHA-256").digest("abc".toByteArray())
        val digest = UpdateManager.sha256Hex(digestBytes)
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", digest)
    }
}
