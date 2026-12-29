package id.dw.terminal.core.brain

/** Rule-based tolerance for casual Indonesian spelling and small typos. */
object BrainLanguage {
    private val slang = mapOf(
        "gmn" to "bagaimana", "gimana" to "bagaimana", "gmana" to "bagaimana",
        "knp" to "kenapa", "knpa" to "kenapa", "brp" to "berapa", "brapa" to "berapa",
        "apaan" to "apa itu", "apasih" to "apa sih", "yg" to "yang", "dgn" to "dengan", "dg" to "dengan",
        "gak" to "tidak", "ga" to "tidak", "nggak" to "tidak", "ngga" to "tidak", "gk" to "tidak", "tdk" to "tidak",
        "sy" to "saya", "gw" to "saya", "gue" to "saya", "aq" to "aku", "km" to "kamu", "kmu" to "kamu", "lu" to "kamu", "lo" to "kamu",
        "skrg" to "sekarang", "skrng" to "sekarang", "tgl" to "tanggal", "hr" to "hari",
        "jelasin" to "jelaskan", "jlskan" to "jelaskan", "bedain" to "bedanya", "makasi" to "makasih", "mksh" to "makasih", "thx" to "thanks"
    )
    // Long, distinctive words only: short ones collide with other real words.
    private val typoTargets = listOf(
        "database", "sqlite", "algoritma", "kotlin", "android", "enkripsi", "antrean", "tumpukan",
        "jelaskan", "perbedaan", "pengertian", "struktur"
    )

    fun normalize(cleaned: String): String {
        // Introductions keep their words untouched so a name is never rewritten.
        if (Regex("^(nama saya|namaku|nama aku) ").containsMatchIn(cleaned)) return cleaned
        return cleaned.split(' ').joinToString(" ") { word ->
            slang[word] ?: word.takeIf { it.length >= 5 && it !in typoTargets }
                ?.let { w -> typoTargets.singleOrNull { oneEditApart(w, it) } } ?: word
        }
    }

    private fun oneEditApart(a: String, b: String): Boolean {
        if (a == b || kotlin.math.abs(a.length - b.length) > 1) return false
        var i = 0
        while (i < a.length && i < b.length && a[i] == b[i]) i++
        return when {
            a.length > b.length -> a.substring(i + 1) == b.substring(i)
            a.length < b.length -> a.substring(i) == b.substring(i + 1)
            // One substitution, or two neighbouring letters swapped.
            else -> a.substring(i + 1) == b.substring(i + 1) ||
                (i + 1 < a.length && a[i] == b[i + 1] && a[i + 1] == b[i] && a.substring(i + 2) == b.substring(i + 2))
        }
    }
}
