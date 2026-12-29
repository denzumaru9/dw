package id.dw.terminal.core.engineering

import android.content.Context
import id.dw.terminal.core.contracts.TaskRisk
import id.dw.terminal.core.policy.PhoneCoreGovernance
import java.io.File
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.security.MessageDigest
import java.util.UUID

data class AuthorizedPatch(val relativePath: String, val expectedSha256: String, val replacement: String,
                           val language: String, val approvalReference: String)
data class PatchValidationResult(val validator: String, val passed: Boolean, val detail: String)
fun interface PatchOwnerApproval { fun isApproved(relativePath: String, expectedSha256: String, approvalReference: String): Boolean }
interface PatchValidator {
    val id: String
    fun validate(relativePath: String, language: String, candidateSource: String): PatchValidationResult
}
data class PatchApplyReport(val applied: Boolean, val relativePath: String, val beforeSha256: String,
                            val afterSha256: String, val rollbackFile: String?,
                            val validations: List<PatchValidationResult>, val reason: String)

/**
 * Bounded source replacement inside an app-private workspace. Both compiler and test
 * validators are mandatory; this pipeline never invokes a shell or arbitrary process.
 */
class AuthorizedPatchPipeline(workspace: File, private val approval: PatchOwnerApproval,
                              validators: List<PatchValidator>) {
    private val root = workspace.canonicalFile
    private val validators = validators.associateBy { it.id }

    init {
        require(workspace.exists() && workspace.isDirectory && !Files.isSymbolicLink(workspace.toPath()))
        require(validators.isNotEmpty() && this.validators.size == validators.size)
        require(this.validators.keys.containsAll(setOf("compiler", "tests"))) {
            "Compiler and test orchestration validators are required before patch application."
        }
        require(this.validators.keys.all { it.matches(Regex("[a-z][a-z0-9_.-]{1,48}")) })
    }

    fun apply(patch: AuthorizedPatch, exactOwnerGrants: Set<String>): PatchApplyReport {
        PhoneCoreGovernance.requireAllowed("brain.engineering", "coding_workflow", TaskRisk.NORMAL)
        require(patch.relativePath in exactOwnerGrants) { "Patch path lacks an exact Owner grant." }
        require(patch.expectedSha256.matches(SHA256) && patch.approvalReference.isNotBlank())
        require(patch.replacement.toByteArray(Charsets.UTF_8).size <= MAX_SOURCE_BYTES)
        require(patch.language in LANGUAGES && validPath(patch.relativePath))
        val target = File(root, patch.relativePath)
        require(isContainedWithoutSymlinks(target, allowMissingLeaf = false)) {
            "Workspace path escapes the root or traverses a symbolic link."
        }
        require(target.isFile && target.length() <= MAX_SOURCE_BYTES)
        val original = target.readBytes()
        val before = sha256(original)
        require(MessageDigest.isEqual(before.toByteArray(), patch.expectedSha256.toByteArray())) {
            "Patch precondition failed: source digest changed."
        }
        require(approval.isApproved(patch.relativePath, before, patch.approvalReference)) {
            "Verified Owner approval is required."
        }
        val results = validators.values.sortedBy { it.id }.map { validator ->
            val result = runCatching { validator.validate(patch.relativePath, patch.language, patch.replacement) }
                .getOrElse { PatchValidationResult(validator.id, false, "validator_exception") }
            if (result.validator != validator.id) PatchValidationResult(validator.id, false, "validator_identity_mismatch") else result
        }
        if (results.any { !it.passed }) {
            return PatchApplyReport(false, patch.relativePath, before, before, null, results, "validation_failed")
        }
        // Re-check after validators: source or parent topology may have changed.
        require(isContainedWithoutSymlinks(target, allowMissingLeaf = false) &&
            target.isFile && sha256(target.readBytes()) == before) {
            "Workspace target changed while validators were running."
        }
        val backup = File(target.parentFile, ".dw-rollback-${UUID.randomUUID()}.bak")
        val staged = File(target.parentFile, ".dw-stage-${UUID.randomUUID()}.tmp")
        try {
            backup.writeBytes(original)
            staged.writeText(patch.replacement, Charsets.UTF_8)
            require(sha256(staged.readBytes()) == sha256(patch.replacement.toByteArray(Charsets.UTF_8)))
            require(isContainedWithoutSymlinks(target, allowMissingLeaf = false) &&
                target.isFile && sha256(target.readBytes()) == before) {
                "Workspace target changed before atomic replacement."
            }
            Files.move(staged.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            return PatchApplyReport(true, patch.relativePath, before, sha256(target.readBytes()), backup.name,
                results, "applied_after_owner_approval_compiler_and_tests")
        } catch (failure: Exception) {
            staged.delete()
            backup.delete()
            throw failure
        }
    }

    fun rollback(report: PatchApplyReport): Boolean {
        PhoneCoreGovernance.requireAllowed("brain.engineering", "coding_workflow", TaskRisk.NORMAL)
        if (!report.applied || report.rollbackFile == null || !validPath(report.relativePath)) return false
        val target = File(root, report.relativePath)
        if (!isContainedWithoutSymlinks(target, allowMissingLeaf = false)) return false
        val backupName = report.rollbackFile
        if (File(backupName).name != backupName ||
            !backupName.matches(Regex("\\.dw-rollback-[0-9a-fA-F-]{36}\\.bak"))) return false
        val backup = File(target.parentFile, backupName)
        if (!isContainedWithoutSymlinks(backup, allowMissingLeaf = false) || !backup.isFile) return false
        if (sha256(target.readBytes()) != report.afterSha256) return false
        Files.move(backup.toPath(), target.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
        return sha256(target.readBytes()) == report.beforeSha256
    }

    /** Reject symlinks in every existing path component, not only the leaf. */
    private fun isContainedWithoutSymlinks(candidate: File, allowMissingLeaf: Boolean): Boolean {
        val rootPath = root.toPath().normalize()
        val candidatePath = candidate.toPath().normalize()
        if (!candidatePath.startsWith(rootPath) || candidatePath == rootPath) return false
        var cursor = rootPath
        val parts = rootPath.relativize(candidatePath)
        for ((index, part) in parts.withIndex()) {
            cursor = cursor.resolve(part)
            val isLeaf = index == parts.nameCount - 1
            if (!Files.exists(cursor, java.nio.file.LinkOption.NOFOLLOW_LINKS)) {
                if (isLeaf && allowMissingLeaf) continue
                return false
            }
            if (Files.isSymbolicLink(cursor)) return false
            if (!isLeaf && !Files.isDirectory(cursor, java.nio.file.LinkOption.NOFOLLOW_LINKS)) return false
        }
        return true
    }

    private fun validPath(path: String): Boolean {
        if (path.isBlank() || path.length > 240 || path.startsWith("/") || '\\' in path || '\u0000' in path) return false
        val parts = path.split('/')
        if (parts.any { it.isBlank() || it == "." || it == ".." }) return false
        val allowedRoots = listOf(
            "src/", "app/", "lib/", "scripts/", "tests/",
            "android/app/src/main/java/", "android/app/src/test/java/"
        )
        if (allowedRoots.none(path::startsWith)) return false
        val blocked = setOf("auth", "authentication", "authorization", "security", "permissions", "identity",
            "session", "crypto", "cryptography", "secret", "secrets", "credential", "credentials",
            "private_keys", ".ssh", "billing", "payment", "deploy", "deployment", "production", "ci", "workflow", "workflows", "actions", ".github", "signing", "keystore", "certificate", "certificates", "release")
        if (parts.any { it.lowercase() in blocked }) return false
        val name = parts.last().lowercase()
        if (name.startsWith(".env") || name in setOf("package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock") || listOf("token", "password", "secret", "private_key").any { it in name }) return false
        return path.substringAfterLast('.', "") in EXTENSIONS
    }

    private fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes)
        .joinToString("") { "%02x".format(it.toInt() and 0xff) }

    companion object {
        /**
         * Creates the only concrete on-device compiler/test combination currently supported.
         * The source workspace remains app-private; SAF write-through is intentionally not implied.
         */
        fun forJavaScript(
            workspace: File,
            context: Context,
            approval: PatchOwnerApproval,
            functionName: String,
            acceptanceCasesJson: String
        ): AuthorizedPatchPipeline = AuthorizedPatchPipeline(
            workspace,
            approval,
            PhoneFirstPatchValidatorFactory.javascript(context, functionName, acceptanceCasesJson)
        )

        private const val MAX_SOURCE_BYTES = 1_000_000
        private val SHA256 = Regex("[0-9a-f]{64}")
        private val LANGUAGES = setOf("kotlin", "java", "python", "javascript", "typescript", "sql", "xml", "text")
        private val EXTENSIONS = setOf("kt", "java", "py", "js", "mjs", "ts", "tsx", "sql", "xml", "md", "txt", "json", "yml", "yaml", "sh", "cpp", "h", "hpp")
    }
}
