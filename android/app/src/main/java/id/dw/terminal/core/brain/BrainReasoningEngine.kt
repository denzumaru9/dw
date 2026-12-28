package id.dw.terminal.core.brain

import java.util.Locale

/** Deterministic port of the evidence-led failure diagnosis rules in dw_engine/reasoning.py. */
class BrainReasoningEngine {
    data class Diagnosis(val code: String, val evidence: String, val repair: String) {
        fun render(): String = buildString {
            append("Klasifikasi kegagalan: ").append(code).append('\n')
            append("Bukti: ").append(evidence.ifBlank { "Tidak ada bukti spesifik." }).append('\n')
            append("Langkah perbaikan: ").append(repair)
        }
    }

    private data class Rule(val code: String, val pattern: Regex, val repair: String)

    private val rules = listOf(
        Rule("OUTPUT_JSON", Regex("invalid json|jsondecodeerror|top-level json", RegexOption.IGNORE_CASE),
            "Perbaiki serialisasi saja: hasilkan satu objek JSON valid, pertahankan patch yang dimaksud, dan jangan membungkusnya dengan Markdown."),
        Rule("SUMMARY_CONTRACT", Regex("summary length|summary must|summary.*20-300", RegexOption.IGNORE_CASE),
            "Perbaiki metadata secara deterministik: berikan ringkasan 20–300 karakter yang menyebut perilaku produksi yang berubah; jangan mendesain ulang implementasi."),
        Rule("PATCH_CONTEXT_MISMATCH", Regex("old snippet occurs|does not apply cleanly|patch target|exact current source|previous patch did not match|stale patch precondition", RegexOption.IGNORE_CASE),
            "Baca ulang file saat ini dari repository, temukan simbol dan invariant di sekitarnya, lalu buat patch berdasarkan source yang tepat. Jangan gunakan ulang snippet yang ditolak."),
        Rule("PATCH_SCOPE", Regex("not relevant to this task|allowlist|in-scope|blocked path|path is not|unexpected target", RegexOption.IGNORE_CASE),
            "Batasi perubahan pada target yang diizinkan. Jika file yang diperlukan berada di luar cakupan, jelaskan batasnya; jangan mencari jalan memutar."),
        Rule("PATCH_LOCALITY", Regex("whole-file rewrite|line similarity|preserve unrelated behavior", RegexOption.IGNORE_CASE),
            "Ganti rewrite seluruh file dengan edit kontekstual minimal. Pertahankan fungsi dan perilaku yang tidak terkait."),
        Rule("SOURCE_CONTRACT", Regex("unresolved project import|missing android|undeclared.*dependency|resource", RegexOption.IGNORE_CASE),
            "Telusuri package, dependency, manifest, resource, dan kontrak yang benar. Gunakan simbol yang telah diverifikasi; jangan mengarang dependency atau resource."),
        Rule("TEST_ASSERTION", Regex("assertionerror|assert .* failed|expected .* actual|tests? failed|failure", RegexOption.IGNORE_CASE),
            "Hubungkan assertion yang gagal dengan perilaku produksi dan input pemicunya. Perbaiki invariant implementasi dan pertahankan regression case."),
        Rule("RUNTIME_EXCEPTION", Regex("traceback|exception|typeerror|valueerror|keyerror|indexerror|runtimeerror", RegexOption.IGNORE_CASE),
            "Telusuri exception ke input dan call path asal. Perbaiki akar masalah dan pertahankan kontrak publik; jangan menelan exception."),
        Rule("TIMEOUT", Regex("timed out|timeout|deadline exceeded", RegexOption.IGNORE_CASE),
            "Tentukan apakah timeout berasal dari kompleksitas algoritma, I/O blocking, atau anggaran waktu yang terlalu kecil. Perbaiki operasi dasarnya sebelum mengubah timeout."),
        Rule("ENVIRONMENT", Regex("command not found|no such file|dependency.*unavailable|module not found|provider.*unavailable", RegexOption.IGNORE_CASE),
            "Pisahkan ketidaktersediaan environment/tool dari cacat kode. Gunakan tool yang sudah tersedia dan laporkan prasyarat eksternal yang tepat."),
        Rule("AUTHORIZATION", Regex("authorization|permission denied|approval required|security.*blocked|protected", RegexOption.IGNORE_CASE),
            "Berhenti pada batas otorisasi. Jelaskan operasi dan izin yang diperlukan; jangan melemahkan kontrol atau menganggap Owner telah menyetujui.")
    )

    fun diagnose(feedback: String): Diagnosis {
        val bounded = feedback.trim().takeLast(MAX_FEEDBACK_CHARS)
        if (bounded.isBlank()) {
            return Diagnosis("NO_EVIDENCE", "", "Periksa kondisi repository dan dapatkan bukti validator konkret sebelum mengubah kode.")
        }
        val lines = bounded.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }.toList()
        val matched = rules.firstOrNull { it.pattern.containsMatchIn(bounded) }
        if (matched != null) {
            val evidence = lines.lastOrNull { matched.pattern.containsMatchIn(it) } ?: lines.last()
            return Diagnosis(matched.code, evidence.take(MAX_EVIDENCE_CHARS), matched.repair)
        }
        return Diagnosis(
            "UNCLASSIFIED_FAILURE",
            lines.takeLast(8).joinToString("\n").takeLast(MAX_EVIDENCE_CHARS),
            "Periksa lokasi kegagalan dan source saat ini sebelum mengedit. Bentuk hipotesis akar masalah yang dapat dibantah, lakukan satu perubahan minimal, lalu validasi. Jika bukti belum cukup, ajukan satu pertanyaan terarah."
        )
    }

    /** Keep actionable diagnostic lines while redacting common credential formats. */
    fun structureFeedback(feedback: String, limit: Int = 12000): String {
        require(limit in 1000..20000) { "Batas feedback harus 1000–20000 karakter." }
        var text = feedback.trim().takeLast(limit)
        if (text.isBlank()) return ""
        text = text.replace(
            Regex("(?i)(api[_-]?key|access[_-]?token|password|secret|authorization)(\\s*[:=]\\s*)\\S+"),
            "$1$2[REDACTED]"
        )
        text = text.replace(
            Regex("(?i)\\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,})\\b"),
            "[REDACTED_CREDENTIAL]"
        )
        text = text.replace(Regex("(?i)Bearer\\s+[A-Za-z0-9._~+/-]+=*"), "Bearer [REDACTED]")
        val lines = text.lineSequence().map { it.trim() }.filter { it.isNotEmpty() }.toList()
        val evidencePattern = Regex("traceback|assertion|exception|error|failed|failure|expected|actual|line \\d+|file \\"|\\.py:|\\.ts:|\\.js:|summary length|old snippet|does not apply|timed out", RegexOption.IGNORE_CASE)
        val evidence = lines.filter { evidencePattern.containsMatchIn(it) }
        return (if (evidence.isEmpty()) lines.takeLast(16) else evidence.takeLast(24))
            .joinToString("\n").takeLast(limit)
    }

    companion object {
        private const val MAX_FEEDBACK_CHARS = 12000
        private const val MAX_EVIDENCE_CHARS = 2400
    }
}
