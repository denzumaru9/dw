package id.dw.terminal.core.brain

/**
 * Small symbolic reasoner over facts stated in the same message: chained comparisons
 * ("A lebih tinggi dari B") and category chains ("semua X adalah Y"). It concludes
 * only what follows from those facts.
 */
object BrainLogic {
    // adjective -> (dimension, direction)
    private val scales = mapOf(
        "tinggi" to ("tinggi" to 1), "rendah" to ("tinggi" to -1),
        "besar" to ("besar" to 1), "kecil" to ("besar" to -1),
        "tua" to ("usia" to 1), "muda" to ("usia" to -1),
        "cepat" to ("cepat" to 1), "lambat" to ("cepat" to -1),
        "berat" to ("berat" to 1), "ringan" to ("berat" to -1),
        "mahal" to ("harga" to 1), "murah" to ("harga" to -1),
        "panjang" to ("panjang" to 1), "pendek" to ("panjang" to -1)
    )
    private val adjectives = scales.keys.joinToString("|")
    private val comparison = Regex("""^(?:jika |kalau |dan |sedangkan )?(.+?) lebih ($adjectives) (?:dari|daripada) (.+)$""")
    private val superlative = Regex("""^(?:maka |jadi |lalu )?(?:siapa|mana|apa)(?: yang)? (?:paling ($adjectives)|ter($adjectives))$""")
    private val pairQuestion = Regex("""^(?:maka |jadi |lalu )?apakah (.+?) lebih ($adjectives) (?:dari|daripada) (.+)$""")
    private val all = Regex("""^(?:jika |kalau |dan )?semua (.+?) (?:adalah|itu) (.+)$""")
    private val member = Regex("""^(?:jika |kalau |dan )?(.+?) (?:adalah|itu) (?:seekor |seorang |sebuah )?(.+)$""")
    private val isQuestion = Regex("""^(?:maka |jadi |lalu )?apakah (.+)$""")

    fun solve(cleaned: String): String? {
        val clauses = cleaned.split(Regex("""[.;,?]\s*|\s+(?=maka |jadi )""")).map { it.trim() }.filter { it.isNotEmpty() }
        if (clauses.size < 2 || clauses.size > 24) return null
        val question = clauses.last()
        val facts = clauses.dropLast(1)
        return compare(facts.flatMap { it.split(" dan ") }, question) ?: classify(facts, question)
    }

    private fun compare(facts: List<String>, question: String): String? {
        val top = superlative.find(question)
        val pair = pairQuestion.find(question)
        val adjective = top?.let { it.groupValues[1].ifEmpty { it.groupValues[2] } } ?: pair?.groupValues?.get(2) ?: return null
        // "pendek" is the opposite of "tinggi" when the facts talk about height.
        val heights = facts.any { Regex(" lebih (tinggi|rendah) ").containsMatchIn(it) }
        val (dimension, direction) = if (adjective == "pendek" && heights) "tinggi" to -1 else scales.getValue(adjective)
        val greater = mutableMapOf<String, MutableSet<String>>() // x -> everything x is greater than
        val names = linkedSetOf<String>()
        for (fact in facts) {
            val m = comparison.find(fact) ?: return null
            val (factDimension, factDirection) = scales.getValue(m.groupValues[2])
            // "pendek" is also the opposite of "tinggi".
            val sign = when {
                factDimension == dimension -> factDirection
                dimension == "tinggi" && m.groupValues[2] == "pendek" -> -1
                else -> return null
            }
            val a = m.groupValues[1].trim()
            val b = m.groupValues[3].trim()
            names += a; names += b
            if (sign > 0) greater.getOrPut(a) { mutableSetOf() }.add(b) else greater.getOrPut(b) { mutableSetOf() }.add(a)
        }
        fun below(start: String): Set<String> {
            val seen = mutableSetOf<String>()
            val queue = ArrayDeque(listOf(start))
            while (queue.isNotEmpty()) greater[queue.removeFirst()].orEmpty().forEach { if (seen.add(it)) queue.add(it) }
            return seen
        }
        if (names.any { it in below(it) }) return "Pernyataannya saling bertentangan, jadi saya tidak bisa menyimpulkan."
        fun exceeds(a: String, b: String) = if (direction > 0) b in below(a) else a in below(b)
        if (pair != null) {
            val a = pair.groupValues[1].trim()
            val b = pair.groupValues[3].trim()
            return when {
                exceeds(a, b) -> "Ya, ${name(a)} lebih $adjective dari ${name(b)}."
                exceeds(b, a) -> "Tidak, justru ${name(b)} yang lebih $adjective dari ${name(a)}."
                else -> "Belum bisa disimpulkan dari pernyataan itu."
            }
        }
        val winner = names.singleOrNull { n -> names.all { it == n || exceeds(n, it) } }
        return winner?.let { "${name(it)} yang paling $adjective." } ?: "Belum bisa ditentukan siapa yang paling $adjective dari pernyataan itu."
    }

    private fun classify(facts: List<String>, question: String): String? {
        var asked = isQuestion.find(question)?.groupValues?.get(1) ?: return null
        val rules = mutableListOf<Pair<String, String>>()
        val members = mutableListOf<Pair<String, String>>()
        for (fact in facts) {
            val rule = all.find(fact)
            if (rule != null) rules += rule.groupValues[1] to rule.groupValues[2]
            else {
                val m = member.find(fact) ?: return null
                members += m.groupValues[1] to m.groupValues[2]
            }
        }
        if (rules.isEmpty() || members.isEmpty()) return null
        asked = asked.replace(Regex(" (adalah|itu|termasuk) "), " ")
        val subject = members.map { it.first }.distinct().firstOrNull { asked.startsWith("$it ") } ?: return null
        val target = asked.removePrefix("$subject ").trim()
        val known = members.filter { it.first == subject }.map { it.second }.toMutableList()
        var at = 0
        while (at < known.size) {
            rules.filter { it.first == known[at] && it.second !in known }.forEach { known += it.second }
            at++
        }
        return if (target in known) "Ya, ${name(subject)} adalah $target, mengikuti pernyataan itu."
        else "Belum bisa disimpulkan bahwa ${name(subject)} adalah $target dari pernyataan itu."
    }

    private fun name(value: String) = value.replaceFirstChar(Char::uppercase)
}
