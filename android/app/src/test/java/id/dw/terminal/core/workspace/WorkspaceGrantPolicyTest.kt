package id.dw.terminal.core.workspace

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WorkspaceGrantPolicyTest {
    @Test fun onlyAnExactOwnerSelectedDocumentUriIsGranted() {
        val selected = "content://provider/document/primary%3Asrc%2FMain.kt"
        val grants = setOf(selected)
        assertTrue(WorkspaceGrantPolicy.isExactGrant(selected, grants))
        assertFalse(WorkspaceGrantPolicy.isExactGrant(
            "content://provider/document/primary%3Asrc%2FMain.kt/child", grants
        ))
        assertFalse(WorkspaceGrantPolicy.isExactGrant(
            "content://provider/document/primary%3Asrc%2FOther.kt", grants
        ))
    }

    @Test fun nonContentUrisCannotBecomeWorkspaceGrants() {
        assertFalse(WorkspaceGrantPolicy.isExactGrant("/storage/emulated/0/src/Main.kt", emptySet()))
        assertFalse(WorkspaceGrantPolicy.isExactGrant("file:///sdcard/src/Main.kt", emptySet()))
    }
    @Test fun repositoryTreeSourcePathAllowlistRejectsSensitiveAndGeneratedPaths() {
        assertTrue(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/java/id/dw/core/Engine.kt"))
        assertTrue(WorkspaceSourcePathPolicy.isAllowed("tests/test_runtime.py"))
        assertTrue(WorkspaceSourcePathPolicy.isAllowed("scripts/check_schema.py"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/AndroidManifest.xml"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/java/id/dw/security/Auth.kt"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/build/generated/BuildConfig.java"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/java/id/dw/.hidden/Secrets.kt"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("../src/Main.kt"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/java/id/dw/core/Token.kt"))
        assertFalse(WorkspaceSourcePathPolicy.isAllowed("android/app/src/main/java/id/dw/core/unknown.bin"))
    }

}
