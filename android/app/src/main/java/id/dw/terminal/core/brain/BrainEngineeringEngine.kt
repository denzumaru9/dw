package id.dw.terminal.core.brain

import java.security.MessageDigest
import java.util.ArrayDeque
import org.json.JSONObject

/**
 * Deterministic engineering analyzers ported from DW's Python specialist modules.
 * These analyzers inspect caller-supplied source snapshots only: they never execute
 * source, invoke a shell, access a repository implicitly, or write files.
 */
class BrainEngineeringEngine {
    data class Finding(
        val rule: String,
        val severity: String,
        val path: String,
        val line: Int,
        val message: String
    )

    data class SourceReport(
        val schema: Int,
        val fileCount: Int,
        val totalCharacters: Int,
        val findings: List<Finding>,
        val dependencyEdges: List<Pair<String, String>>,
        val dependencyCycles: List<List<String>>,
        val sha256ByPath: Map<String, String>,
        val limitations: List<String>
    )

    data class SqlReport(
        val schema: Int,
        val path: String,
        val findingCount: Int,
        val findings: List<Finding>,
        val verdict: String,
        val limitations: List<String>
    )

    fun reviewSource(source: String, language: String, path: String = "<input>"): List<Finding> {
        require(source.isNotBlank() && source.length <= MAX_SOURCE_CHARS) { "Source must contain 1..$MAX_SOURCE_CHARS characters." }
        require(language.lowercase() in SUPPORTED_LANGUAGES) { "Unsupported source language." }
        val findings = mutableListOf<Finding>()
        fun add(rule: String, severity: String, regex: Regex, message: String) {
            regex.findAll(source).forEach { match ->
                val line = source.substring(0, match.range.first).count { it == '\n' } + 1
                findings += Finding(rule, severity, path, line, message)
            }
        }
        add("POSSIBLE_SECRET", "HIGH", SECRET_PATTERN,
            "Possible credential or secret literal. Move it to protected configuration and rotate if exposed.")
        add("DYNAMIC_CODE_EXECUTION", "HIGH", DYNAMIC_EXEC_PATTERN,
            "Dynamic code execution requires strict input and trust-boundary review.")
        add("PROCESS_SPAWN", "HIGH", PROCESS_PATTERN,
            "Process execution expands the attack surface; review argument boundaries and authorization.")
        add("BROAD_EXCEPTION", "MEDIUM", BROAD_EXCEPTION_PATTERN,
            "Broad exception handling can hide failures; prefer typed errors and explicit recovery.")
        add("EMPTY_EXCEPTION_HANDLER", "HIGH", EMPTY_CATCH_PATTERN,
            "Empty exception handler silently discards failure evidence.")
        add("TODO_OR_FIXME", "INFO", TODO_PATTERN,
            "Unresolved TODO/FIXME marker may indicate incomplete implementation.")
        add("SQL_STRING_CONCATENATION", "HIGH", SQL_CONCAT_PATTERN,
            "SQL assembled through string concatenation may permit injection; prefer bound parameters.")
        add("TLS_VERIFICATION_DISABLED", "CRITICAL", TLS_DISABLED_PATTERN,
            "TLS certificate or hostname verification appears disabled.")
        add("UNBOUNDED_LOOP", "LOW", UNBOUNDED_LOOP_PATTERN,
            "Potentially unbounded loop; verify cancellation and resource limits.")
        return findings.distinctBy { Triple(it.rule, it.path, it.line) }
            .sortedWith(compareBy<Finding>({ severityRank(it.severity) }, { it.path }, { it.line }, { it.rule }))
            .take(MAX_FINDINGS)
    }

    fun auditSourceBundle(bundle: String): SourceReport {
        val sources = parseSourceBundle(bundle)
        val total = sources.values.sumOf { it.length }
        require(total <= MAX_BUNDLE_CHARS) { "Combined source bundle exceeds $MAX_BUNDLE_CHARS characters." }
        val findings = mutableListOf<Finding>()
        val edges = sortedSetOf<Pair<String, String>>(compareBy<Pair<String, String>>({ it.first }, { it.second }))
        val sha = linkedMapOf<String, String>()
        sources.toSortedMap().forEach { (path, source) ->
            val language = languageFor(path)
            findings += reviewSource(source, language, path)
            sha[path] = digest(source)
            val imports = IMPORT_PATTERN.findAll(source).mapNotNull { match -> match.groupValues.drop(1).firstOrNull { it.isNotBlank() }?.trim() }
            imports.forEach { imported ->
                val target = sources.keys.firstOrNull { candidate ->
                    candidate == imported || candidate.removeSuffix(extension(candidate)) == imported ||
                        candidate.endsWith("/$imported") || candidate.endsWith("/$imported.kt") ||
                        candidate.endsWith("/$imported.py")
                }
                if (target != null && target != path) edges += path to target
            }
        }
        val cycles = findCycles(sources.keys, edges)
        return SourceReport(
            schema = 1,
            fileCount = sources.size,
            totalCharacters = total,
            findings = findings.distinctBy { Triple(it.rule, it.path, it.line) }
                .sortedWith(compareBy<Finding>({ severityRank(it.severity) }, { it.path }, { it.line })).take(MAX_FINDINGS),
            dependencyEdges = edges.toList(),
            dependencyCycles = cycles,
            sha256ByPath = sha,
            limitations = listOf(
                "Audit covers only explicitly supplied source snapshots; it does not crawl the device or remote repository.",
                "Import edges are conservative lexical matches, not a compiler-resolved dependency graph.",
                "Static findings are review signals, not proof of exploitability or correctness.",
                "Source code is never executed and no files are modified."
            )
        )
    }

    fun reviewPostgresMigration(sql: String, path: String = "<input>"): SqlReport {
        require(sql.length <= MAX_SOURCE_CHARS) { "SQL input exceeds the source limit." }
        val cleaned = sql.replace(BLOCK_COMMENT, " ").replace(LINE_COMMENT, " ")
        val findings = mutableListOf<Finding>()
        var offset = 0
        cleaned.split(';').forEach { statement ->
            SQL_RULES.forEach { rule ->
                val match = rule.pattern.find(statement)
                if (match != null && !(rule.id == "NOT_NULL_WITHOUT_DEFAULT" && DEFAULT_PATTERN.containsMatchIn(statement))) {
                    val line = cleaned.substring(0, (offset + match.range.first).coerceAtMost(cleaned.length)).count { it == '\n' } + 1
                    findings += Finding(rule.id, rule.severity, path, line, rule.message)
                }
            }
            val write = UNBOUNDED_SQL_WRITE.find(statement)
            if (write != null && !WHERE_PATTERN.containsMatchIn(statement)) {
                val line = cleaned.substring(0, offset.coerceAtMost(cleaned.length)).count { it == '\n' } + 1
                findings += Finding("UNBOUNDED_WRITE", "HIGH", path, line,
                    "UPDATE/DELETE has no WHERE clause; verify intentional full-table modification.")
            }
            offset += statement.length + 1
        }
        val bounded = findings.distinctBy { Triple(it.rule, it.path, it.line) }.take(MAX_FINDINGS)
        return SqlReport(
            schema = 1, path = path, findingCount = bounded.size, findings = bounded,
            verdict = if (bounded.isEmpty()) "NO_STATIC_FINDINGS" else "REVIEW_REQUIRED",
            limitations = listOf(
                "Heuristic static scan; not a PostgreSQL parser or proof of safety.",
                "Dynamic SQL, procedural code, triggers, dependency effects, and runtime lock behavior require database-backed review."
            )
        )
    }

    fun extractCodeBlocks(raw: String, language: String): List<String> {
        require(raw.length <= MAX_BUNDLE_CHARS) { "Input exceeds extraction limit." }
        val expected = language.lowercase()
        require(expected in SUPPORTED_LANGUAGES || expected == "any") { "Unsupported extraction language." }
        val blocks = FENCED_BLOCK.findAll(raw).mapNotNull { match ->
            val tag = match.groupValues[1].lowercase()
            val code = match.groupValues[2].trim()
            if (code.isEmpty() || (expected != "any" && tag.isNotEmpty() && tag != expected)) null else code
        }.take(MAX_FILES).toList()
        return blocks
    }

    /** Convert selected technical documents into bounded chunks for the existing encrypted CoreStore. */
    fun extractKnowledgeChunks(bundle: String): List<String> {
        val sources = parseSourceBundle(bundle)
        return sources.toSortedMap().flatMap { (path, source) ->
            val normalized = source.replace(Regex("\\s+"), " ").trim()
            normalized.chunked(KNOWLEDGE_CHUNK_CHARS).mapIndexed { index, chunk ->
                "Sumber teknis: $path · bagian ${index + 1}\n$chunk"
            }
        }.take(MAX_KNOWLEDGE_CHUNKS)
    }

    /**
     * Validate proposal-only patch JSON against explicitly supplied source anchors.
     * This never writes files, executes code, or treats a model response as authority.
     */
    fun validatePatchProposal(raw: String, sourceBundle: String, allowedPaths: Set<String>? = null): String {
        if (raw.isBlank() || raw.length > MAX_PROPOSAL_CHARS) {
            return "PROPOSAL_REJECTED: model output is empty or exceeds the proposal bound."
        }
        if (!sourceBundle.contains("=== FILE:")) {
            return "PROPOSAL_ONLY_NOT_ANCHORED\n" + raw.take(MAX_PROPOSAL_CHARS) +
                "\nSource snapshots were not supplied; no file path or edit anchor can be verified. Nothing was changed."
        }
        return runCatching {
            require(sourceBundle.length <= MAX_MODEL_SOURCE_CHARS) { "Source exceeds the local coding prompt budget; narrow to one relevant source file." }
            val sources = parseSourceBundle(sourceBundle)
            val jsonText = raw.trim().removePrefix("```json").removePrefix("```").removeSuffix("```").trim()
            val payload = JSONObject(jsonText)
            val summary = payload.optString("summary").trim()
            require(payload.optString("status") == "proposal_ready" && summary.isNotEmpty()) {
                "Expected status=proposal_ready and a non-empty summary."
            }
            val edits = payload.optJSONArray("edits") ?: error("Missing edits array.")
            require(edits.length() in 1..8) { "Proposal must contain 1..8 edits." }
            val updated = sources.toMutableMap()
            val touched = linkedSetOf<String>()
            val editSummary = mutableListOf<String>()
            for (index in 0 until edits.length()) {
                val edit = edits.getJSONObject(index)
                require(edit.length() == 3 && edit.has("path") && edit.has("old") && edit.has("new")) {
                    "Edit ${index + 1} must contain only path, old, and new."
                }
                val path = edit.getString("path")
                val old = edit.getString("old")
                val replacement = edit.getString("new")
                require(path in sources && (allowedPaths == null || path in allowedPaths) && !isProtectedEditPath(path) && old.isNotEmpty() && replacement.isNotEmpty() && old != replacement) {
                    "Edit ${index + 1} is outside the declared target set, targets a protected path, or is not anchored to a supplied source file."
                }
                val current = updated.getValue(path)
                val first = current.indexOf(old)
                require(first >= 0 && current.indexOf(old, first + old.length) < 0) {
                    "Edit ${index + 1} anchor must occur exactly once in $path."
                }
                updated[path] = current.replaceRange(first, first + old.length, replacement)
                touched += path
                editSummary += "$path · anchor verified"
            }
            require(updated.values.sumOf { it.length } <= MAX_BUNDLE_CHARS) { "Updated source exceeds the bundle budget." }
            buildString {
                append("PROPOSAL_READY · ").append(summary).append("\n")
                append("Edits verified: ").append(edits.length()).append("\n")
                editSummary.forEach { append("- ").append(it).append("\n") }
                touched.sorted().forEach { path ->
                    append("SHA-256 source ").append(path).append(": ").append(digest(sources.getValue(path))).append("\n")
                    append("SHA-256 candidate ").append(path).append(": ").append(digest(updated.getValue(path))).append("\n")
                }
                append("Status: proposal only. No repository file was modified, no code was executed, and no tests were run.")
            }
        }.getOrElse { error ->
            "PROPOSAL_REJECTED: ${error.message?.take(240) ?: error::class.java.simpleName}. No file was modified."
        }
    }

    fun algorithmVerificationReadiness(candidate: String, oracle: String, caseCount: Int): String {
        if (candidate.isBlank() || oracle.isBlank() || caseCount !in 1..500) {
            return "NEEDS_INPUT: provide candidate code, an independent oracle, and 1..500 explicit cases."
        }
        return "BLOCKED: Android Core does not execute arbitrary candidate/oracle source. The Python verifier requires trusted callables and explicitly states it is not sandboxed. No PASS result can be claimed until a separately isolated execution adapter exists."
    }

    private fun isProtectedEditPath(path: String): Boolean {
        val parts = path.split('/').map { it.lowercase() }
        val blocked = setOf("auth", "authentication", "authorization", "security", "policy", "permission", "permissions", "identity", "session", "crypto", "cryptography", "secret", "secrets", "credential", "credentials", "private_keys", "billing", "payment", "deploy", "deployment", "production")
        val name = parts.lastOrNull().orEmpty()
        return parts.any { it in blocked } || path.startsWith(".github/workflows/") || path.startsWith(".github/actions/") || name == ".env" || name.startsWith(".env.") || listOf("token", "password", "api_key", "private_key").any { it in name } || name.endsWith(".pem") || name.endsWith(".p12") || name.endsWith(".pfx")
    }
    private fun parseSourceBundle(bundle: String): Map<String, String> {
        require(bundle.length in 1..MAX_BUNDLE_CHARS) { "Source bundle must contain 1..$MAX_BUNDLE_CHARS characters." }
        val starts = FILE_MARKER.findAll(bundle).toList()
        require(starts.isNotEmpty()) { "Use '=== FILE: relative/path ===' before each source file." }
        require(starts.size <= MAX_FILES) { "At most $MAX_FILES source files are accepted per audit." }
        val result = linkedMapOf<String, String>()
        starts.forEachIndexed { index, marker ->
            val path = marker.groupValues[1].trim()
            require(path.matches(PATH_PATTERN) && path.split('/').none { it == "." || it == ".." }) {
                "Unsafe source path in bundle."
            }
            val begin = marker.range.last + 1
            val end = starts.getOrNull(index + 1)?.range?.first ?: bundle.length
            val source = bundle.substring(begin, end).trim()
            require(source.isNotEmpty() && source.length <= MAX_SOURCE_CHARS) { "Source file $path is empty or too large." }
            require(result.put(path, source) == null) { "Duplicate source path: $path" }
        }
        return result
    }

    private fun findCycles(paths: Set<String>, edges: Set<Pair<String, String>>): List<List<String>> {
        val adjacency = paths.associateWith { mutableListOf<String>() }.toMutableMap()
        edges.forEach { (from, to) -> adjacency.getValue(from).add(to) }
        val visiting = mutableSetOf<String>()
        val visited = mutableSetOf<String>()
        val stack = ArrayDeque<String>()
        val cycles = sortedSetOf<String>()
        fun visit(node: String) {
            if (node in visiting) {
                val cycle = stack.toList().dropWhile { it != node } + node
                cycles += cycle.sorted().joinToString("|")
                return
            }
            if (!visited.add(node)) return
            visiting += node
            stack.addLast(node)
            adjacency[node].orEmpty().sorted().forEach(::visit)
            stack.removeLast()
            visiting -= node
        }
        paths.sorted().forEach(::visit)
        return cycles.map { it.split('|') }.take(MAX_FILES)
    }

    private fun digest(value: String): String = MessageDigest.getInstance("SHA-256")
        .digest(value.toByteArray(Charsets.UTF_8))
        .joinToString("") { "%02x".format(it.toInt() and 0xff) }

    private fun languageFor(path: String): String = when (extension(path)) {
        ".py" -> "python"
        ".kt" -> "kotlin"
        ".java" -> "java"
        ".js", ".jsx" -> "javascript"
        ".ts", ".tsx" -> "typescript"
        ".sql" -> "sql"
        else -> "text"
    }

    private fun extension(path: String): String = path.substringAfterLast('.', "").let { if (it.isEmpty()) "" else ".$it" }

    private fun severityRank(value: String): Int = when (value) {
        "CRITICAL" -> 0
        "HIGH" -> 1
        "MEDIUM" -> 2
        "LOW" -> 3
        else -> 4
    }

    companion object {
        const val MAX_FILES = 8
        const val MAX_SOURCE_CHARS = 24_000
        const val MAX_BUNDLE_CHARS = 96_000
        const val MAX_FINDINGS = 100
        private const val MAX_PROPOSAL_CHARS = 30_000
        private const val MAX_MODEL_SOURCE_CHARS = 3_000
        private const val KNOWLEDGE_CHUNK_CHARS = 3000
        const val MAX_KNOWLEDGE_CHUNKS = 100
        private val SUPPORTED_LANGUAGES = setOf("python", "kotlin", "java", "javascript", "typescript", "sql", "text")
        private val PATH_PATTERN = Regex("[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*")
        private val FILE_MARKER = Regex("(?m)^=== FILE: ([^\\r\\n]{1,180}) ===\\s*\\n")
        private val FENCED_BLOCK = Regex("(?s)```([A-Za-z0-9_+-]{0,24})\\s*\\n(.*?)\\n```")
        private val IMPORT_PATTERN = Regex("(?m)^\\s*(?:import\\s+([A-Za-z0-9_.$/]+)|from\\s+([A-Za-z0-9_.$/]+)\\s+import)")
        private val SECRET_PATTERN = Regex("""(?i)\b(api[_-]?key|access[_-]?token|secret|password|private[_-]?key)\b\s*[:=]\s*["'][^"']{8,}["']""")
        private val DYNAMIC_EXEC_PATTERN = Regex("""(?i)\b(eval|exec)\s*\(""")
        private val PROCESS_PATTERN = Regex("""(?i)(Runtime\.getRuntime\(\)\.exec|ProcessBuilder\s*\(|subprocess\.(run|Popen|call)\s*\()""")
        private val BROAD_EXCEPTION_PATTERN = Regex("""(?i)(catch\s*\([^)]*(Exception|Throwable)|except\s+(Exception|BaseException))""")
        private val EMPTY_CATCH_PATTERN = Regex("""(?s)catch\s*\([^)]*\)\s*\{\s*\}""")
        private val TODO_PATTERN = Regex("""(?i)\b(TODO|FIXME|XXX)\b""")
        private val SQL_CONCAT_PATTERN = Regex("""(?is)\b(SELECT|UPDATE|DELETE|INSERT)\b.{0,160}(\+|%s|format\s*\()""")
        private val TLS_DISABLED_PATTERN = Regex("""(?i)(trustAllCerts|ALLOW_ALL_HOSTNAME_VERIFIER|HostnameVerifier\s*\{\s*_,\s*_\s*->\s*true|checkServerTrusted\s*\([^)]*\)\s*\{\s*\})""")
        private val UNBOUNDED_LOOP_PATTERN = Regex("""(?m)while\s*\(\s*true\s*\)|while\s+True\s*:""")
        private val BLOCK_COMMENT = Regex("""(?s)/\*.*?\*/""")
        private val LINE_COMMENT = Regex("""(?m)--[^\n]*""")
        private val DEFAULT_PATTERN = Regex("""(?i)\bDEFAULT\b""")
        private val WHERE_PATTERN = Regex("""(?i)\bWHERE\b""")
        private val UNBOUNDED_SQL_WRITE = Regex("""(?i)\b(UPDATE\s+[\w.]+\s+SET|DELETE\s+FROM\s+[\w.]+)\b""")
        private data class Rule(val id: String, val severity: String, val pattern: Regex, val message: String)
        private val SQL_RULES = listOf(
            Rule("DESTRUCTIVE_DDL", "HIGH", Regex("""(?i)\b(DROP\s+(TABLE|COLUMN|SCHEMA)|TRUNCATE(?:\s+TABLE)?)\b"""), "Destructive DDL requires explicit data-loss and recovery review."),
            Rule("NONCONCURRENT_INDEX", "MEDIUM", Regex("""(?i)\bCREATE\s+(UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)"""), "Index creation may block writes; assess CONCURRENTLY and transaction constraints."),
            Rule("NOT_NULL_WITHOUT_DEFAULT", "HIGH", Regex("""(?i)\bADD\s+COLUMN\b[^;]*\bNOT\s+NULL\b"""), "Adding a required column may need a staged backfill or safe default."),
            Rule("TABLE_TYPE_REWRITE_REVIEW", "MEDIUM", Regex("""(?i)\bALTER\s+TABLE\b[^;]*\bALTER\s+COLUMN\b[^;]*\bTYPE\b"""), "Column type changes can rewrite or lock large tables; inspect version-specific behavior.")
        )
    }
}
