package id.dw.terminal

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateManagerContractTest {
    @Test
    fun trustedDownloadUrlsRequireHttpsAndExactAllowlistedHost() {
        assertTrue(UpdateManager.isTrustedDownloadUrl("https://api.github.com/repos/denzumaru9/dw/releases/latest"))
        assertTrue(UpdateManager.isTrustedDownloadUrl("https://release-assets.githubusercontent.com/download/file.apk"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("http://api.github.com/repos/denzumaru9/dw"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://api.github.com.evil.example/file"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://attacker@api.github.com/file"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://api.github.com/file#fragment"))
        assertFalse(UpdateManager.isTrustedDownloadUrl("https://api.github.com:8443/file"))
        assertTrue(UpdateManager.isTrustedDownloadUrl("https://API.GITHUB.COM/repos/denzumaru9/dw"))
    }

    @Test
    fun updaterAcceptsOnlySafeApkAssetNames() {
        assertTrue(UpdateManager.isSafeApkAssetName("dw-terminal-v1.apk"))
        assertFalse(UpdateManager.isSafeApkAssetName("../dw.apk"))
        assertFalse(UpdateManager.isSafeApkAssetName("dw.apk?download=1"))
        assertFalse(UpdateManager.isSafeApkAssetName("dw.zip"))
    }

    @Test
    fun updaterRejectsApksOutsideDeviceMinSdkRange() {
        assertTrue(UpdateManager.isCompatibleMinSdk(26, 31))
        assertTrue(UpdateManager.isCompatibleMinSdk(31, 31))
        assertFalse(UpdateManager.isCompatibleMinSdk(32, 31))
        assertFalse(UpdateManager.isCompatibleMinSdk(25, 31))
    }

    @Test
    fun updaterRequiresNonEmptyExactSignerSetMatch() {
        assertTrue(UpdateManager.sameSigningCertificateSet(setOf("a", "b"), setOf("b", "a")))
        assertFalse(UpdateManager.sameSigningCertificateSet(emptySet(), emptySet()))
        assertFalse(UpdateManager.sameSigningCertificateSet(setOf("a"), emptySet()))
        assertFalse(UpdateManager.sameSigningCertificateSet(setOf("a"), setOf("b")))
    }

    @Test
    fun sha256HexUsesLowercaseFixedLengthDigest() {
        assertEquals(
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
            UpdateManager.sha256Hex("abc".toByteArray())
        )
        assertEquals("616263", UpdateManager.hexDigest("abc".toByteArray()))
    }
}
