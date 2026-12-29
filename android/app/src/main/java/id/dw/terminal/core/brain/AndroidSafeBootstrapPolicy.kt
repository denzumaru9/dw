package id.dw.terminal.core.brain

import java.io.File
import java.nio.file.Files

/** Kotlin parity for Python safe_bootstrap.py exact-path grants; authorizes only new source files. */
object AndroidSafeBootstrapPolicy {
    data class Result(val accepted: Set<String>, val errors: List<String>) {
        val authorized: Boolean get() = accepted.isNotEmpty() && errors.isEmpty()
    }
    private val roots = listOf("src/", "app/", "lib/", "scripts/", "tests/", "android/app/src/main/java/", "android/app/src/test/java/")
    private val extensions = setOf("ts", "tsx", "js", "jsx", "mjs", "cjs", "py", "kt", "java", "xml",
        "css", "scss", "json", "md", "yml", "yaml", "toml", "txt", "sh", "sql", "html", "htm", "svg",
        "cpp", "cc", "cxx", "hpp", "hh", "hxx", "h")
    private val blocked = setOf("auth", "authentication", "authorization", "security", "permission", "permissions",
        "identity", "session", "crypto", "cryptography", "secret", "secrets", "credential", "credentials",
        "private_keys", ".ssh", "billing", "payment", "deploy", "deployment", "production")
    private val blockedNames = setOf(".env", "id_rsa", "id_ed25519", "id_ecdsa", "id_dsa", "package.json", "pnpm-lock.yaml", "yarn.lock", "package-lock.json")

    fun validate(rawPaths: List<String>, repositoryRoot: File, maxPaths: Int = 8): Result {
        if (rawPaths.isEmpty() || rawPaths.size > maxPaths) return Result(emptySet(), listOf("grant_count_invalid"))
        if (rawPaths.distinct().size != rawPaths.size) return Result(emptySet(), listOf("duplicate_paths"))
        if (!repositoryRoot.isDirectory || Files.isSymbolicLink(repositoryRoot.toPath())) return Result(emptySet(), listOf("repository_root_invalid"))
        val root = repositoryRoot.canonicalFile
        val errors = rawPaths.mapNotNull { path -> validateOne(path, root)?.let { "$path:$it" } }
        return if (errors.isEmpty()) Result(rawPaths.toSet(), emptyList()) else Result(emptySet(), errors)
    }

    fun revalidate(path: String, repositoryRoot: File, immutableGrant: Set<String>): Boolean =
        repositoryRoot.isDirectory && !Files.isSymbolicLink(repositoryRoot.toPath()) &&
            path in immutableGrant && validateOne(path, repositoryRoot.canonicalFile) == null

    private fun validateOne(raw: String, root: File): String? {
        if (raw.isBlank() || raw.length > 240 || raw.startsWith("/") || '\\' in raw || '\u0000' in raw) return "invalid_relative_path"
        if (raw.any { it in "*?[]{}" }) return "pattern_not_allowed"
        val parts = raw.split('/')
        if (parts.any { it.isBlank() || it == "." || it == ".." }) return "path_not_normalized"
        if (roots.none(raw::startsWith)) return "root_not_allowed"
        val suffix = raw.substringAfterLast('.', "").lowercase()
        if (suffix !in extensions) return "extension_not_allowed"
        val lowerParts = parts.map { it.lowercase() }.toSet()
        val stemParts = parts.last().substringBeforeLast('.').lowercase().replace('-', '_').split('_').toSet()
        if ((lowerParts + stemParts).any { it in blocked }) return "sensitive_path"
        val name = parts.last().lowercase()
        if (name in blockedNames || name.startsWith(".env.") ||
            listOf("secret", "credential", "private_key", "id_rsa", "token", "password", "api_key").any { it in name }) return "sensitive_filename"
        if (suffix in setOf("pem", "key", "p12", "pfx")) return "private_key_file"
        val target = File(root, raw)
        val canonical = runCatching { target.canonicalFile }.getOrNull() ?: return "canonicalization_failed"
        if (!canonical.path.startsWith(root.path + File.separator)) return "path_escape"
        var cursor: File? = target.parentFile
        while (cursor != null && cursor != root) {
            if (Files.isSymbolicLink(cursor.toPath())) return "symlink_traversal"
            cursor = cursor.parentFile
        }
        if (Files.isSymbolicLink(target.toPath())) return "symlink_target"
        if (target.exists()) return "target_already_exists"
        if (target.parentFile?.isDirectory != true) return "parent_missing"
        return null
    }
}
