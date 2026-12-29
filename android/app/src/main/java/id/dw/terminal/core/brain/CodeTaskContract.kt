package id.dw.terminal.core.brain

import org.json.JSONArray
import org.json.JSONObject

/** Structured, bounded coding task contract; it grants no repository write authority. */
data class CodeTaskContract(
    val goal: String,
    val language: String,
    val targetPaths: List<String>,
    val targetSymbols: List<String>,
    val invariants: List<String>,
    val constraints: List<String>,
    val acceptanceCases: List<String>
) {
    init {
        require(goal.isNotBlank() && goal.length <= MAX_GOAL_CHARS)
        require(language in LANGUAGES)
        require(targetPaths.size <= MAX_ITEMS && targetPaths.distinct().size == targetPaths.size)
        require(targetPaths.all(::validRelativePath))
        require(targetSymbols.size <= MAX_ITEMS && targetSymbols.all { it.isNotBlank() && it.length <= MAX_ITEM_CHARS })
        require(invariants.size <= MAX_ITEMS && invariants.all { it.isNotBlank() && it.length <= MAX_ITEM_CHARS })
        require(constraints.size <= MAX_ITEMS && constraints.all { it.isNotBlank() && it.length <= MAX_ITEM_CHARS })
        require(acceptanceCases.size in 1..MAX_ITEMS && acceptanceCases.all { it.isNotBlank() && it.length <= MAX_ITEM_CHARS })
    }

    fun validateTargets(inventory: Set<String>): List<String> =
        targetPaths.filterNot { it in inventory }

    companion object {
        private const val MAX_GOAL_CHARS = 1000
        private const val MAX_ITEM_CHARS = 500
        private const val MAX_ITEMS = 64
        private val LANGUAGES = setOf("kotlin", "java", "python", "javascript", "typescript", "sql", "xml", "text")

        fun parse(json: String): CodeTaskContract {
            require(json.length in 2..16_000) { "Structured coding task JSON is missing or too large." }
            val root = JSONObject(json)
            require(root.optInt("schema_version", -1) == 1) { "Unsupported coding task schema version." }
            fun values(key: String): List<String> {
                val array = root.optJSONArray(key) ?: JSONArray()
                require(array.length() <= MAX_ITEMS) { "$key exceeds its item bound." }
                return (0 until array.length()).map { index ->
                    array.getString(index).trim().also {
                        require(it.isNotEmpty() && it.length <= MAX_ITEM_CHARS) { "$key contains an invalid item." }
                    }
                }
            }
            return CodeTaskContract(
                goal = root.getString("goal").trim(),
                language = root.getString("language").lowercase(),
                targetPaths = values("target_paths"),
                targetSymbols = values("target_symbols"),
                invariants = values("invariants"),
                constraints = values("constraints"),
                acceptanceCases = values("acceptance_cases")
            )
        }

        private fun validRelativePath(path: String): Boolean {
            if (path.isBlank() || path.length > 240 || path.startsWith("/") || '\\' in path || '\u0000' in path) return false
            val parts = path.split('/')
            if (parts.any { it.isBlank() || it == "." || it == ".." }) return false
            val sensitive = setOf("auth", "authentication", "authorization", "security", "secrets", "credentials", "deployment", "production")
            return parts.none { it.lowercase() in sensitive } &&
                !parts.last().lowercase().contains("secret") &&
                !parts.last().lowercase().contains("token")
        }
    }
}
