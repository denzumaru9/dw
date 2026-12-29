package id.dw.terminal.core.engineering

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.security.MessageDigest

class AuthorizedPatchPipelineTest {
    @get:Rule val temp = TemporaryFolder()
    private fun digest(value: String) = MessageDigest.getInstance("SHA-256")
        .digest(value.toByteArray()).joinToString("") { "%02x".format(it.toInt() and 0xff) }
    private fun validator(name: String, pass: Boolean = true) = object : PatchValidator {
        override val id = name
        override fun validate(relativePath: String, language: String, candidateSource: String) =
            PatchValidationResult(id, pass && candidateSource.contains("accepted"), "fixture")
    }
    private fun validators(pass: Boolean = true) = listOf(validator("compiler", pass), validator("tests", pass))
    private fun workspace(): File {
        val root = temp.newFolder("workspace")
        File(root, "src").mkdirs()
        File(root, "src/Main.kt").writeText("old source")
        return root
    }
    private fun patch() = AuthorizedPatch("src/Main.kt", digest("old source"), "accepted source", "kotlin", "owner-approval-1")

    @Test fun appliesOnlyAfterOwnerApprovalCompilerAndTestsThenRollsBack() {
        val root = workspace()
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, ref -> ref == "owner-approval-1" }, validators())
        val report = pipeline.apply(patch(), setOf("src/Main.kt"))
        assertTrue(report.applied)
        assertEquals("accepted source", File(root, "src/Main.kt").readText())
        assertTrue(pipeline.rollback(report))
        assertEquals("old source", File(root, "src/Main.kt").readText())
    }

    @Test fun rejectsMissingCompilerOrTestOrchestrator() {
        val root = workspace()
        assertFalse(runCatching {
            AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, listOf(validator("compiler")))
        }.isSuccess)
    }

    @Test fun rejectsMissingGrantAndStaleSourceDigest() {
        val root = workspace()
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators())
        assertFalse(runCatching { pipeline.apply(patch(), emptySet()) }.isSuccess)
        File(root, "src/Main.kt").writeText("changed")
        assertFalse(runCatching { pipeline.apply(patch(), setOf("src/Main.kt")) }.isSuccess)
    }

    @Test fun failedCompilerOrTestsDoesNotMutateSource() {
        val root = workspace()
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators(false))
        val report = pipeline.apply(patch(), setOf("src/Main.kt"))
        assertFalse(report.applied)
        assertEquals("old source", File(root, "src/Main.kt").readText())
    }

    @Test fun rejectsSensitivePathEvenWhenOwnerGrantIsPresent() {
        val root = workspace()
        File(root, "src/secrets").mkdirs()
        File(root, "src/secrets/Token.kt").writeText("old")
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators())
        val bad = AuthorizedPatch("src/secrets/Token.kt", digest("old"), "accepted", "kotlin", "owner-approval-1")
        assertFalse(runCatching { pipeline.apply(bad, setOf(bad.relativePath)) }.isSuccess)
    }
    @Test fun rejectsSymlinkedParentEvenWhenItResolvesInsideWorkspace() {
        val root = workspace()
        val link = File(root, "src-link")
        java.nio.file.Files.createSymbolicLink(link.toPath(), File(root, "src").toPath())
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators())
        val redirected = AuthorizedPatch(
            "src-link/Main.kt", digest("old source"), "accepted source", "kotlin", "owner-approval-1"
        )
        assertFalse(runCatching { pipeline.apply(redirected, setOf(redirected.relativePath)) }.isSuccess)
        assertEquals("old source", File(root, "src/Main.kt").readText())
    }

    @Test fun rechecksSourceDigestAfterValidatorsFinish() {
        val root = workspace()
        val mutating = object : PatchValidator {
            override val id = "compiler"
            override fun validate(relativePath: String, language: String, candidateSource: String): PatchValidationResult {
                File(root, relativePath).writeText("changed during validation")
                return PatchValidationResult(id, true, "fixture")
            }
        }
        val pipeline = AuthorizedPatchPipeline(
            root, PatchOwnerApproval { _, _, _ -> true }, listOf(mutating, validator("tests"))
        )
        assertFalse(runCatching { pipeline.apply(patch(), setOf("src/Main.kt")) }.isSuccess)
        assertEquals("changed during validation", File(root, "src/Main.kt").readText())
    }

    @Test fun rollbackRejectsSymlinkedBackup() {
        val root = workspace()
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators())
        val report = pipeline.apply(patch(), setOf("src/Main.kt"))
        assertTrue(report.applied)
        val backup = File(File(root, "src"), report.rollbackFile!!)
        val saved = File(root, "saved-original")
        backup.renameTo(saved)
        java.nio.file.Files.createSymbolicLink(backup.toPath(), saved.toPath())
        assertFalse(pipeline.rollback(report))
        assertEquals("accepted source", File(root, "src/Main.kt").readText())
    }

    @Test fun acceptsExactGrantedSourceFilesUnderTheDwAndroidTreeButNotManifestOrBuildFiles() {
        val root = temp.newFolder("workspace")
        val javaRoot = File(root, "android/app/src/main/java/id/dw/terminal/core/brain")
        javaRoot.mkdirs()
        val target = File(javaRoot, "Feature.kt")
        target.writeText("old source")
        val pipeline = AuthorizedPatchPipeline(root, PatchOwnerApproval { _, _, _ -> true }, validators())
        val relative = "android/app/src/main/java/id/dw/terminal/core/brain/Feature.kt"
        val allowed = AuthorizedPatch(relative, digest("old source"), "accepted source", "kotlin", "owner-approval-1")
        assertTrue(pipeline.apply(allowed, setOf(relative)).applied)
        val manifest = AuthorizedPatch(
            "android/app/src/main/AndroidManifest.xml", digest("old source"), "accepted source", "xml", "owner-approval-1"
        )
        assertFalse(runCatching { pipeline.apply(manifest, setOf(manifest.relativePath)) }.isSuccess)
    }

}
