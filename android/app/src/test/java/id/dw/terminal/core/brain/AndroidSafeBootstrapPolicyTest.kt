package id.dw.terminal.core.brain

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class AndroidSafeBootstrapPolicyTest {
    @get:Rule val temp = TemporaryFolder()

    @Test fun acceptsOnlyExactNewSourcePathsWithinApprovedRoots() {
        val root = temp.newFolder("repo")
        File(root, "src").mkdirs()
        val result = AndroidSafeBootstrapPolicy.validate(listOf("src/NewWorker.kt"), root)
        assertTrue(result.authorized)
        assertTrue(AndroidSafeBootstrapPolicy.revalidate("src/NewWorker.kt", root, result.accepted))
        File(root, "src/NewWorker.kt").writeText("created")
        assertFalse(AndroidSafeBootstrapPolicy.revalidate("src/NewWorker.kt", root, result.accepted))
    }

    @Test fun rejectsTraversalPatternsSensitivePathsAndExistingFiles() {
        val root = temp.newFolder("repo")
        File(root, "src").mkdirs()
        File(root, "src/Already.kt").writeText("existing")
        val bad = listOf("../src/Escape.kt", "src/../auth/Bypass.kt", "src/*.kt",
            "src/TokenHelper.kt", "src/package.json", "src/package-lock.json", "src/Already.kt", "android/New.kt")
        bad.forEach { path ->
            assertFalse(path, AndroidSafeBootstrapPolicy.validate(listOf(path), root).authorized)
        }
    }

    @Test fun rejectsDuplicateOrOversizedGrantSetsAtomically() {
        val root = temp.newFolder("repo")
        File(root, "lib").mkdirs()
        assertFalse(AndroidSafeBootstrapPolicy.validate(listOf("lib/A.kt", "lib/A.kt"), root).authorized)
        assertFalse(AndroidSafeBootstrapPolicy.validate((1..9).map { "lib/F$it.kt" }, root).authorized)
    }
    @Test fun acceptsSafeFilesUnderTheActualDwAndroidRepositoryRoots() {
        val root = temp.newFolder("dw-repo")
        val javaRoot = File(root, "android/app/src/main/java/id/dw/terminal/core/brain")
        javaRoot.mkdirs()
        val accepted = "android/app/src/main/java/id/dw/terminal/core/brain/NewCapability.kt"
        assertTrue(AndroidSafeBootstrapPolicy.validate(listOf(accepted), root).authorized)
        assertFalse(AndroidSafeBootstrapPolicy.validate(listOf("android/app/build.gradle"), root).authorized)
        assertFalse(AndroidSafeBootstrapPolicy.validate(listOf("android/app/src/main/AndroidManifest.xml"), root).authorized)
    }

}
