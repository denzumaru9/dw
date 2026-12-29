package id.dw.terminal.core.brain

/**
 * Kotlin port of dw_engine.problem_analysis.analyze_problem_text relation extraction.
 * Only explicit English/Indonesian phrases count; anything else stays unparsed.
 * Shared fixtures keep this list aligned with the Python reference.
 */
object BrainTextRelations {
    data class Relation(val kind: String, val left: String, val right: String)
    data class Extraction(val relations: List<Relation>, val parsed: List<String>, val unparsed: List<String>)

    private const val DEPENDS = """depends\s+on|requires|must\s+follow|bergantung\s+pada|membutuhkan|harus\s+(?:dilakukan\s+)?setelah"""
    private const val BEFORE = """must\s+(?:happen\s+|be\s+done\s+)?before|precedes|harus\s+(?:dilakukan\s+)?sebelum"""
    private const val CONFLICTS = """conflicts\s+with|is\s+incompatible\s+with|cannot\s+coexist\s+with|bertentangan\s+dengan|tidak\s+(?:bisa|dapat)\s+bersamaan\s+dengan"""
    private const val WORD = """[\p{L}\p{N}_]"""

    fun extract(titles: Map<String, String>, statements: List<String>): Extraction {
        require(titles.size <= BrainControlCycle.MAX_REQUIREMENTS)
        require(statements.size <= 200 && statements.all { it.isNotBlank() && it.length <= 2000 }) {
            "Statements must contain at most 200 non-empty strings of at most 2000 characters."
        }
        val labels = titles.mapValues { (id, title) -> labelPattern(id, title) }
        val found = sortedSetOf<Relation>(compareBy({ it.kind }, { it.left }, { it.right }))
        val parsed = mutableListOf<String>()
        val unparsed = mutableListOf<String>()
        for (statement in statements) {
            val matches = mutableSetOf<Relation>()
            // Cheap prefilter: a relation needs two distinct requirement labels in the statement.
            val present = labels.filterValues { Regex(it, RegexOption.IGNORE_CASE).containsMatchIn(statement) }
            for ((left, l) in present) for ((right, r) in present) {
                if (left == right) continue
                for ((pattern, relation) in patterns(l, r, left, right)) {
                    if (Regex(pattern, RegexOption.IGNORE_CASE).containsMatchIn(statement)) matches += relation
                }
            }
            if (matches.size == 1) {
                parsed += statement
                found += matches
            } else unparsed += statement
        }
        return Extraction(found.toList(), parsed, unparsed)
    }

    private fun labelPattern(id: String, title: String): String {
        val expanded = linkedSetOf<String>()
        for (label in listOf(id, title)) {
            val normalized = label.trim().replace(Regex("[_-]+"), " ")
            expanded += normalized
            val words = normalized.split(Regex("\\s+")).filter { it.isNotEmpty() }
            if (words.size == 1) {
                val word = words[0]
                if (word.endsWith("e") && word.length > 3) {
                    expanded += word.dropLast(1) + "ation"
                    expanded += word.dropLast(1) + "ion"
                }
                expanded += word + "ment"
                if (word.endsWith("y") && word.length > 3) expanded += word.dropLast(1) + "ies"
            }
        }
        val alternatives = expanded.sortedByDescending { it.length }.joinToString("|") { label ->
            label.split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString("""[\s_-]+""") { Regex.escape(it) }
        }
        return "(?<!$WORD)(?:$alternatives)(?!$WORD)"
    }

    private fun patterns(l: String, r: String, left: String, right: String): List<Pair<String, Relation>> {
        val depends = Relation("depends", left, right)
        val conflicts = Relation("conflicts", left, right)
        return listOf(
            """$l\s+(?:$DEPENDS)\s+$r""" to depends,
            """$l\s+(?:$BEFORE)\s+$r""" to Relation("depends", right, left),
            """$l\s+(?:$CONFLICTS)\s+$r""" to conflicts,
            """$l\s+(?:may|can|should)?\s*(?:only\s+)?(?:start|begin|proceed|run)\s+only\s+once\s+(?:the\s+)?$r\s+(?:has\s+)?(?:finished|completed|passed|is\s+green)""" to depends,
            """$r\s+is\s+(?:a\s+)?prerequisite\s+for\s+$l""" to depends,
            """$l\s+is\s+blocked\s+pending\s+$r""" to depends,
            """(?:do\s+not|don't|jangan)\s+(?:begin|start|mulai)\s+$l\s+until\s+(?:the\s+)?$r(?!$WORD)""" to depends,
            """$l\s+is\s+conditional\s+on\s+(?:(?:a|the)\s+)?(?:recorded\s+|formal\s+|written\s+)?$r""" to depends,
            """$r\s+comes\s+first[;,]\s*$l\s+follows\s+(?:it|that)""" to depends,
            """$l\s+(?:must|has\s+to|needs\s+to)\s+wait\s+for\s+$r""" to depends,
            """$l\s+is\s+gated\s+on\s+$r""" to depends,
            """$l\s+cannot\s+(?:be\s+)?(?:started|launched|released)\s+before\s+$r""" to depends,
            """$l\s+(?:can|may)\s+(?:start|begin)\s+after\s+$r\s+(?:is\s+)?(?:finished|complete|completed)""" to depends,
            """once\s+$r\s+(?:is\s+)?(?:frozen|finalized|approved|complete)[,;:]?\s*$l\s+(?:can|may)\s+(?:start|begin|proceed)""" to depends,
            """$l\s+tidak\s+(?:dapat|bisa)\s+berjalan\s+bersama\s+$r""" to conflicts,
            """$l\s+(?:deployment|mode|operation)\s+excludes\s+(?:the\s+)?$r""" to conflicts,
            """$l\s+(?:excludes|tidak\s+termasuk)\s+(?:the\s+)?$r""" to conflicts
        )
    }
}
