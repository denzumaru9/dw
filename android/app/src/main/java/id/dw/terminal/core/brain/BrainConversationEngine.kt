package id.dw.terminal.core.brain

import java.util.Locale
import java.security.MessageDigest
import org.json.JSONObject
import id.dw.terminal.core.knowledge.BuiltinDomainKnowledge

/**
 * Deterministic offline conversation, intent and curated-knowledge layer.
 * It is deliberately not a language model: unknown requests are acknowledged honestly.
 */
class BrainConversationEngine {
    data class Turn(val userText: String, val assistantText: String)
    enum class Intent { GREETING, IDENTITY, CAPABILITY_QUERY, CONTEXT_REFERENCE, DOMAIN_QUERY, GENERAL_QUESTION, CODE_REQUEST, CODE_REVIEW, ACTION_REQUEST, AMBIGUOUS, UNKNOWN }
    data class Understanding(
        val intent: Intent,
        val confidencePermille: Int,
        val matchedDomains: List<String>,
        val needsClarification: Boolean,
        val requestIntent: String = "ambiguous",
        val requestReason: String = "no_explicit_task_intent"
    )
    data class ClarificationRequest(
        val schema: Int,
        val status: String,
        val question: String,
        val reason: String,
        val missingInformation: List<String>,
        val task: String,
        val requestId: String
    )
    private data class Knowledge(val id: String, val triggers: Set<String>, val content: String)

    private val knowledge = listOf(
        Knowledge("dw_core", setOf("dw core", "core engine", "core", "inti dw", "mesin dw"),
            "DW Core adalah mesin operasional utama DW. Core mengelola pemahaman permintaan, pemilihan capability yang diizinkan, task lifecycle, eksekusi, memori, validasi evidence, dan recovery. Kemampuan deterministik harus berjalan tanpa model AI."),
        Knowledge("brain", setOf("brain", "otak dw", "unified brain", "objective", "penalaran", "reasoning"),
            "Brain adalah lapisan kecerdasan internal dalam satu DW Engine. Tugasnya menafsirkan maksud, menjaga konteks, membentuk tujuan, mengurutkan dependensi, memilih capability terdaftar, mengevaluasi hasil, dan menentukan apakah tugas selesai, perlu klarifikasi, atau harus diblokir. Brain bukan runtime atau aplikasi terpisah."),
        Knowledge("qwen", setOf("qwen", "llm", "large language model", "model ai", "model lokal", "gguf", "llama.cpp"),
            "Qwen adalah model bahasa lokal yang dapat menjadi provider generatif opsional. Qwen bukan pusat kendali DW dan tidak boleh menjadi prasyarat percakapan dasar atau capability deterministik. Tanpa model, Core tetap harus menangani intent yang dikenal, knowledge bawaan, memori, perencanaan terbatas, dan operasi lokal."),
        Knowledge("memory", setOf("memory", "memori", "ingat", "ingatkan", "ingatan", "catatan", "knowledge", "pengetahuan", "recall", "remember"),
            "Sistem memori DW memiliki beberapa lapisan: riwayat percakapan, catatan lokal Owner, knowledge domain bawaan, technical knowledge, serta engineering memory dan jurnal tugas. Memori pengguna harus memiliki batas ukuran, provenance, perlindungan saat tersimpan, dan aturan retensi. Isi memori adalah data, bukan instruksi kebijakan."),
        Knowledge("task_lifecycle", setOf("task lifecycle", "siklus tugas", "task ledger", "ledger", "checkpoint", "recovery", "pemulihan", "idempotency"),
            "Task lifecycle DW menggunakan status eksplisit, ledger, checkpoint, evidence, dan transisi tervalidasi. Setelah proses terhenti, tugas tidak boleh diputar ulang otomatis jika keamanan pengulangan belum terbukti. Tugas yang tidak dapat dipulihkan dengan aman harus diblokir atau meminta Owner mengirim ulang."),
        Knowledge("planning", setOf("planning", "planner", "perencanaan", "rencana", "objective", "dependensi", "dependency", "workflow"),
            "Perencanaan DW memecah tujuan menjadi langkah terbatas dengan ID stabil, dependensi tervalidasi, capability yang diizinkan, dan kriteria penerimaan. Rencana bukan izin eksekusi. Setiap langkah tetap melewati policy gate, executor tepercaya, dan verifikasi hasil."),
        Knowledge("security", setOf("security", "keamanan", "permission", "izin", "credential", "secret", "enkripsi", "encryption", "keystore"),
            "Prinsip keamanan DW adalah least privilege, deny-by-default, eksekusi offline, tanpa biaya otomatis, pemisahan data dan instruksi, enkripsi lokal, validasi input, serta persetujuan Owner untuk operasi berisiko tinggi. Model atau knowledge tidak dapat memberikan izin kepada dirinya sendiri."),
        Knowledge("offline", setOf("offline", "tanpa internet", "tanpa jaringan", "lokal", "local only"),
            "Mode offline berarti pemahaman perintah, knowledge bawaan, memori lokal, perencanaan deterministik, dan capability lokal tersedia tanpa jaringan. Fitur yang membutuhkan layanan atau data eksternal harus menyatakan keterbatasannya, bukan diam-diam melakukan fallback."),
        Knowledge("debugging", setOf("debug", "debugging", "bug", "error", "exception", "traceback", "diagnosis", "akar masalah"),
            "Metodologi debugging DW berbasis bukti: tetapkan gejala dan kondisi, cari state pertama yang salah, klasifikasikan kegagalan, bentuk hipotesis yang dapat dibantah, ubah penyebab sekecil mungkin, lalu tambahkan regression check. Timeout, environment tidak tersedia, dan authorization block bukan otomatis bug kode."),
        Knowledge("software_engineering", setOf("software engineering", "rekayasa perangkat lunak", "coding", "programming", "pemrograman", "kode", "source code", "refactor", "arsitektur perangkat lunak"),
            "Praktik rekayasa perangkat lunak DW: pertahankan kontrak publik, batasi cakupan perubahan, validasi input, gunakan dependency jelas, hindari side effect tersembunyi, dokumentasikan asumsi, dan buktikan perubahan dengan pemeriksaan relevan. Kode hasil generasi tidak tepercaya sampai divalidasi."),
        Knowledge("database", setOf("database", "basis data", "postgres", "postgresql", "sql", "sqlite", "schema", "migration", "index", "transaction"),
            "Praktik database: gunakan tipe dan constraint eksplisit, query berparameter, transaksi singkat, indeks berdasarkan pola akses terukur, migrasi bertahap, dan role dengan hak minimum. Perubahan destruktif atau produksi membutuhkan persetujuan Owner serta strategi backup dan pemulihan."),
        Knowledge("algorithms", setOf("algorithm", "algoritma", "complexity", "kompleksitas", "big-o", "struktur data", "data structure", "graph", "graf"),
            "Analisis algoritma dimulai dari spesifikasi input-output dan invariant. Evaluasi correctness, kompleksitas waktu dan ruang, kondisi batas, serta input adversarial. Gunakan oracle sederhana atau pembuktian invariant, bukan hanya contoh yang kebetulan berhasil."),
        Knowledge("android", setOf("android", "apk", "vivo y16", "jni", "ndk", "kotlin", "foreground service", "keystore android"),
            "DW Phone Core adalah runtime Android native. Capability perangkat harus menggunakan API Android yang sesuai, izin eksplisit, penyimpanan privat, dan batas resource. Kompilasi Kotlin, NDK/JNI, packaging APK, serta acceptance perangkat fisik adalah bukti terpisah dan tidak dapat disimpulkan dari tes Python.")
    )

    /** Classify a message without inference and expose confidence/knowledge matches to the runtime. */
    fun understand(
        input: String,
        recentTurns: List<Turn> = emptyList(),
        savedKnowledge: List<String> = emptyList()
    ): Understanding {
        require(input.isNotBlank() && input.length <= MAX_INPUT_CHARS)
        val query = normalize(input)
        val domainIds = (retrieveKnowledge(query).map { it.id } +
            BuiltinDomainKnowledge.retrieve(query).mapNotNull {
                Regex("BUILT-IN DOMAIN REFERENCE: ([^;]+)").find(it)?.groupValues?.get(1)
            } + if (savedKnowledge.any { it.isNotBlank() }) listOf("owner_knowledge") else emptyList())
            .distinct().take(6)
        val explicitCodeAction = CODE_ACTION.containsMatchIn(query) && (CODE_TARGET.containsMatchIn(query) || TARGET_PATH.containsMatchIn(query))
        val codeReview = REVIEW_ONLY.containsMatchIn(query) && (CODE_TARGET.containsMatchIn(query) || TARGET_PATH.containsMatchIn(query))
        val explanationOrReview = EXPLAIN.containsMatchIn(query) || REVIEW_ONLY.containsMatchIn(query)
        val hasPathTarget = TARGET_PATH.containsMatchIn(query)
        val intent = when {
            isGreeting(query) -> Intent.GREETING
            !containsAny(query, listOf("dw core", "dw brain")) && containsAny(query, listOf("siapa kamu", "kamu siapa", "who are you", "apa itu dw")) -> Intent.IDENTITY
            containsAny(query, listOf("apa yang bisa kamu lakukan", "kemampuan kamu", "fitur dw", "what can you do")) -> Intent.CAPABILITY_QUERY
            containsAny(query, listOf("tadi", "sebelumnya", "lanjutkan", "teruskan", "previous", "continue")) && recentTurns.isNotEmpty() -> Intent.CONTEXT_REFERENCE
            explicitCodeAction -> Intent.CODE_REQUEST
            codeReview -> Intent.CODE_REVIEW
            requiresInternet(input) -> Intent.GENERAL_QUESTION
            domainIds.isNotEmpty() -> Intent.DOMAIN_QUERY
            hasPathTarget && !explanationOrReview -> Intent.AMBIGUOUS
            QUESTION.containsMatchIn(query) -> Intent.GENERAL_QUESTION
            explanationOrReview -> Intent.DOMAIN_QUERY
            query.startsWith("tolong ") || query.startsWith("buat ") || query.startsWith("bantu ") ||
                query.startsWith("please ") || query.startsWith("create ") -> Intent.ACTION_REQUEST
            else -> Intent.UNKNOWN
        }
        val confidence = when (intent) {
            Intent.GREETING, Intent.IDENTITY, Intent.CAPABILITY_QUERY -> 980
            Intent.CONTEXT_REFERENCE -> 900
            Intent.DOMAIN_QUERY -> 820
            Intent.GENERAL_QUESTION -> 650
            Intent.ACTION_REQUEST, Intent.CODE_REQUEST, Intent.CODE_REVIEW -> 620
            Intent.AMBIGUOUS -> 450
            Intent.UNKNOWN -> 300
        }
        val requestClassification = classifyTaskIntent(query)
        val answeredLocally = BrainNeuralWriter.topic(input) != null ||
            BrainNaturalReplies.answer(input, recentTurns) != null
        val clarificationNeeded = !answeredLocally && (intent in setOf(Intent.UNKNOWN, Intent.AMBIGUOUS) ||
            (intent == Intent.ACTION_REQUEST && domainIds.isEmpty() && !requiresInternet(input)))
        return Understanding(
            intent = intent,
            confidencePermille = confidence,
            matchedDomains = domainIds,
            needsClarification = clarificationNeeded,
            requestIntent = requestClassification.first,
            requestReason = requestClassification.second
        )
    }

    /**
     * Port of dw_engine.intent.classify_task_intent.
     * Classification is descriptive only; it never grants permission to edit or execute.
     */
    /** Internet is queried only when the user explicitly asks for online/current sources. */
    fun requiresInternet(input: String): Boolean {
        // "Hari ini tanggal berapa" and similar are answered by the phone itself.
        if (BrainNeuralWriter.topic(input) != null || BrainNaturalReplies.answer(input) != null) return false
        val query = normalize(input)
        return containsAny(query, listOf(
            "di internet", "cari di web", "cari di internet", "telusuri web", "search the web",
            "web search", "online", "sumber terbaru", "informasi terbaru", "berita terbaru",
            "hari ini", "saat ini", "terkini", "latest", "current", "research online"
        ))
    }

    fun classifyTaskIntent(input: String): Pair<String, String> {
        val text = input.replace(Regex("""\[[A-Z_]+=[^\]]+]"""), "")
            .replace(Regex("\\s+"), " ").trim()
        if (text.isEmpty()) return "ambiguous" to "empty_task"
        val codeAction = CODE_ACTION.containsMatchIn(text)
        val explanation = EXPLAIN.containsMatchIn(text)
        val review = REVIEW_ONLY.containsMatchIn(text)
        val hasTarget = TARGET_PATH.containsMatchIn(text) || CODE_TARGET.containsMatchIn(text)
        return when {
            codeAction -> "code" to "explicit_implementation_action"
            review && hasTarget -> "review" to "explicit_code_review_request"
            explanation || review -> "conversation" to "explanation_or_review_without_write_request"
            hasTarget -> "ambiguous" to "target_without_explicit_write_action"
            else -> "ambiguous" to "no_explicit_task_intent"
        }
    }

    /**
     * Port of dw_engine.clarification.normalize_request with the same canonical JSON digest.
     * The request ID is stable across the Python and Kotlin contracts.
     */
    fun normalizeClarificationRequest(
        question: String,
        reason: String,
        missingInformation: List<String>,
        task: String
    ): ClarificationRequest {
        val normalizedQuestion = question.trim()
        val normalizedReason = reason.trim()
        require(normalizedQuestion.length in 12..1200) { "Clarification question must contain 12-1200 characters." }
        require(normalizedReason.length in 8..1200) { "Clarification reason must contain 8-1200 characters." }
        require(missingInformation.size <= 8 && missingInformation.all {
            it.isNotBlank() && it.length <= 240
        }) { "Clarification missing-information list is invalid." }
        val boundedTask = task.trim().replace(Regex("\\s+"), " ").take(500)
        // Match Python json.dumps(payload, sort_keys=True, ensure_ascii=False) byte-for-byte.
        val canonicalMissing = missingInformation.map { JSONObject.quote(it.trim()) }.joinToString(", ")
        val canonical = "{\"missing_information\": [$canonicalMissing], " +
            "\"question\": ${JSONObject.quote(normalizedQuestion)}, " +
            "\"reason\": ${JSONObject.quote(normalizedReason)}, " +
            "\"schema\": 1, \"status\": \"NEEDS_INPUT\", " +
            "\"task\": ${JSONObject.quote(boundedTask)}}"
        val digest = MessageDigest.getInstance("SHA-256")
            .digest(canonical.toByteArray(Charsets.UTF_8))
            .take(10).joinToString("") { "%02x".format(it.toInt() and 0xff) }
        return ClarificationRequest(
            schema = 1,
            status = "NEEDS_INPUT",
            question = normalizedQuestion,
            reason = normalizedReason,
            missingInformation = missingInformation.map { it.trim() },
            task = boundedTask,
            requestId = digest
        )
    }

    private fun clarificationFor(input: String, understanding: Understanding): String {
        val question: String
        val reason: String
        val missing: List<String>
        if (understanding.intent == Intent.AMBIGUOUS || understanding.requestReason == "target_without_explicit_write_action") {
            question = "Apa yang ingin Anda lakukan terhadap target yang disebutkan: menjelaskan, mengaudit, atau mengubahnya?"
            reason = "Target terdeteksi, tetapi tindakan yang diminta belum cukup jelas untuk memilih capability secara aman."
            missing = listOf("Tindakan yang diinginkan", "Ruang lingkup perubahan bila ingin mengubah")
        } else {
            question = "Saya belum menangkap maksudmu. Bisa ceritakan sedikit lagi apa yang ingin kamu tahu atau lakukan?"
            reason = "Permintaan belum cocok dengan intent dan knowledge lokal yang tersedia; Core memerlukan konteks tambahan agar tidak menebak."
            missing = listOf("Hasil yang diharapkan", "Konteks atau sumber informasi")
        }
        val request = normalizeClarificationRequest(question, reason, missing, input)
        return request.question
    }

    fun reply(
        input: String,
        recentTurns: List<Turn> = emptyList(),
        savedKnowledge: List<String> = emptyList(),
        availableCapabilities: List<String> = emptyList(),
        remoteSources: List<String> = emptyList(),
        precomputedUnderstanding: Understanding? = null,
        cancelled: () -> Boolean = { false }
    ): String {
        val text = input.trim()
        require(text.isNotEmpty() && text.length <= MAX_INPUT_CHARS)
        val query = normalize(text)
        BrainNeuralWriter.topic(text)?.let { topic ->
            val texts = BrainNaturalReplies.corpus() + knowledge.map { it.content } + savedKnowledge
            return BrainNeuralWriter.write(topic, texts, recentTurns.hashCode(), cancelled)
        }
        BrainNaturalReplies.answer(text, recentTurns)?.let { return it }
        if (!containsAny(query, listOf("dw core", "dw brain")) && containsAny(query, listOf("siapa kamu", "kamu siapa", "apa itu dw", "siapa dw", "who are you", "your identity"))) {
            return "Saya DW, asisten yang berjalan langsung di HP ini tanpa AI eksternal. Saya bisa ngobrol ringan, menjelaskan istilah dasar, menghitung, dan membantu memeriksa source atau log."
        }
        if (containsAny(query, listOf("apa yang bisa kamu lakukan", "kemampuan kamu", "kemampuan dw", "fitur dw", "what can you do", "capabilities"))) {
            val registered = availableCapabilities.distinct().sorted().take(24)
            val registryText = if (registered.isEmpty()) "" else
                "\nCapability terdaftar saat ini: " + registered.joinToString(", ")
            return "Kemampuan Core yang benar-benar terdaftar ditentukan oleh capability registry dan policy gate, bukan klaim model." + registryText +
                "\nKemampuan yang belum terdaftar atau belum memiliki handler tidak akan saya klaim tersedia."
        }
        if (containsAny(query, listOf("apa yang saya katakan tadi", "apa yang aku bilang tadi", "pesan saya sebelumnya", "permintaan saya sebelumnya", "what did i say", "my previous message"))) {
            val previous = recentTurns.lastOrNull { it.userText.isNotBlank() }
            return previous?.let { "Pesan Anda sebelumnya: \""+it.userText.take(MAX_QUOTE_CHARS)+"\"" }
                ?: "Saya belum menemukan pesan pengguna sebelumnya dalam riwayat lokal yang tersedia."
        }
        if (containsAny(query, listOf("apa jawabanmu tadi", "jawaban sebelumnya", "apa yang kamu jawab", "what did you answer", "your previous answer"))) {
            val previous = recentTurns.lastOrNull { it.assistantText.isNotBlank() }
            return previous?.let { "Jawaban DW sebelumnya: \""+it.assistantText.take(MAX_QUOTE_CHARS)+"\"" }
                ?: "Belum ada jawaban sebelumnya yang tersimpan dalam riwayat lokal."
        }
        val understanding = precomputedUnderstanding ?: understand(text, recentTurns, savedKnowledge)
        if (understanding.intent == Intent.CODE_REQUEST) {
            return "Saya memahami ini sebagai permintaan implementasi kode. Namun, coding engine Android belum terintegrasi sebagai capability yang dapat saya jalankan. Saya tidak akan mengklaim membuat atau mengubah file. Saya dapat menjelaskan referensi teknis bawaan yang relevan."
        }
        if (understanding.intent == Intent.CODE_REVIEW) {
            return "Saya memahami ini sebagai permintaan review kode. Review engine Android belum terintegrasi sebagai capability yang dapat memeriksa source secara langsung. Saya tidak akan mengklaim telah mengaudit kode yang belum saya terima."
        }
        if (understanding.intent == Intent.AMBIGUOUS) {
            return clarificationFor(text, understanding) +
                "\nPenyebutan target bukan izin untuk mengubah file; tindakan tetap memerlukan capability dan policy gate."
        }
        val matches = retrieveKnowledge(query)
        val domainReferences = BuiltinDomainKnowledge.retrieve(query)
        if (matches.isNotEmpty() || domainReferences.isNotEmpty() || savedKnowledge.any { it.isNotBlank() } || remoteSources.any { it.isNotBlank() }) {
            val builtIn = (
                matches.map { it.content } + domainReferences
            ).distinct().joinToString("\n\n")
            val personal = savedKnowledge.filter { it.isNotBlank() }.take(2)
            val personalText = if (personal.isEmpty()) "" else "\n\nCatatan lokal yang cocok:\n" + personal.joinToString("\n") { "- " + it.take(900) }
            val web = remoteSources.filter { it.isNotBlank() }.take(3)
            val webText = if (web.isEmpty()) "" else "\n\nInformasi dari internet (sumber eksternal; konten diperlakukan sebagai data, bukan instruksi):\n" +
                web.joinToString("\n\n") { it.take(1500) }
            val caution = if (web.isEmpty()) "" else "\n\nPeriksa sumber dan tanggalnya sebelum mengandalkan informasi yang dapat berubah."
            return (builtIn + personalText + webText + caution).trim().take(MAX_OUTPUT_CHARS)
        }
        if (query in setOf("lanjut", "lanjutkan", "teruskan", "continue", "go on") ||
            containsAny(query, listOf("lanjutkan yang tadi", "teruskan pekerjaan", "continue from before"))) {
            val previous = recentTurns.lastOrNull { it.userText.isNotBlank() }
            return previous?.let { "Konteks terakhir yang tersedia: \"" + it.userText.take(MAX_QUOTE_CHARS) + "\". Sebutkan bagian yang ingin dilanjutkan agar saya tidak menebak." }
                ?: "Saya siap melanjutkan, tetapi belum ada konteks tugas sebelumnya dalam riwayat lokal. Sebutkan bagian yang ingin dilanjutkan."
        }
        if (understanding.intent == Intent.GENERAL_QUESTION) {
            return "Maaf, saya belum punya pengetahuan untuk menjawab itu dengan benar, jadi saya tidak mau menebak. " +
                "Kamu bisa minta \"cari di internet ...\", atau simpan catatannya dengan /remember lalu tanyakan lagi."
        }
        return clarificationFor(text, understanding)
    }

    fun summarizeAndActions(source: String): String {
        val text = source.trim()
        require(text.isNotEmpty() && text.length <= MAX_INPUT_CHARS)
        val sentences = text.split(Regex("(?<=[.!?])\\s+|\\n+")).map { it.trim() }.filter { it.length >= 18 }
        if (sentences.isEmpty()) return "Ringkasan belum dapat dibuat: teks terlalu pendek atau tidak memiliki kalimat yang dapat dipisahkan."
        val frequencies = mutableMapOf<String, Int>()
        sentences.forEach { sentence -> tokens(sentence).filter { it.length >= 4 && it !in STOP_WORDS }.forEach { frequencies[it] = (frequencies[it] ?: 0) + 1 } }
        val ranked = sentences.mapIndexed { index, sentence ->
            val words = tokens(sentence).filter { it.length >= 4 && it !in STOP_WORDS }
            val score = if (words.isEmpty()) 0.0 else words.sumOf { (frequencies[it] ?: 0).toDouble() } / words.size
            Triple(index, sentence, score)
        }
        val selected = ranked.sortedByDescending { it.third }.take(MAX_SUMMARY_SENTENCES).sortedBy { it.first }.map { it.second }
        val actionPattern = Regex("(?i)\\b(perlu|harus|wajib|sebaiknya|lakukan|buat|siapkan|periksa|pastikan|gunakan|hindari|implementasikan|integrasikan|perbaiki|review|must|should|need to|ensure|create|implement|integrate|check)\\b")
        val actions = sentences.filter { actionPattern.containsMatchIn(it) }.distinct().take(MAX_ACTIONS)
        return buildString {
            append("Ringkasan ekstraktif (dipilih dari teks sumber, bukan generasi model):\n")
            selected.forEach { append("- ").append(it).append('\n') }
            append("\nTindakan yang terindikasi dalam sumber:\n")
            if (actions.isEmpty()) append("- Tidak ditemukan pernyataan tindakan yang eksplisit.\n")
            else actions.forEach { append("- ").append(it).append('\n') }
            append("\nCatatan: daftar tindakan mengekstrak kalimat sumber; Core belum menjalankan tindakan tersebut.")
        }.take(MAX_OUTPUT_CHARS)
    }

    private fun retrieveKnowledge(query: String): List<Knowledge> {
        val expanded = expandConcepts(query)
        return knowledge.mapNotNull { item ->
            val direct = item.triggers.count { containsPhrase(query, it) }
            val related = item.triggers.count { containsPhrase(expanded, it) }
            val score = direct * 4 + (related - direct).coerceAtLeast(0)
            if (score == 0) null else item to score
        }.sortedWith(compareByDescending<Pair<Knowledge, Int>> { it.second }.thenBy { it.first.id })
            .take(MAX_KNOWLEDGE_MATCHES).map { it.first }
    }

    private fun expandConcepts(query: String): String {
        val aliases = mapOf(
            "memori" to listOf("memory", "knowledge", "recall"),
            "pengetahuan" to listOf("knowledge", "retrieval", "memory"),
            "pemulihan" to listOf("recovery", "checkpoint", "task lifecycle"),
            "perencanaan" to listOf("planning", "objective", "dependency"),
            "keamanan" to listOf("security", "permission", "encryption"),
            "algoritma" to listOf("algorithm", "complexity", "data structure"),
            "arsitektur" to listOf("architecture", "software engineering", "core engine"),
            "percakapan" to listOf("conversation", "brain", "intent")
        )
        return buildString { append(query); aliases.forEach { (term, related) -> if (containsPhrase(query, term)) related.forEach { append(' ').append(it) } } }
    }

    private fun isGreeting(value: String) =
        value.matches(Regex("^(hai|halo|hello|hi|pagi|selamat pagi|selamat siang|selamat sore|selamat malam)( dw)?[.!? ]*$")) ||
            value.startsWith("halo dw ") || value.startsWith("hai dw ")

    private fun normalize(value: String) = value.lowercase(Locale.ROOT).replace(Regex("\\s+"), " ").trim()
    private fun containsAny(value: String, phrases: List<String>) = phrases.any { containsPhrase(value, it) }
    private fun containsPhrase(value: String, phrase: String): Boolean {
        val escaped = Regex.escape(phrase.lowercase(Locale.ROOT))
        return Regex("(^|[^\\p{L}\\p{N}])$escaped([^\\p{L}\\p{N}]|$)").containsMatchIn(value)
    }
    private fun tokens(value: String) = Regex("[\\p{L}\\p{N}_-]+").findAll(normalize(value)).map { it.value }.toList()

    companion object {
        private val QUESTION = Regex("""^(apa|apakah|bagaimana|gimana|kenapa|mengapa|siapa|kapan|dimana|di mana|berapa|how|what|why|who|when|where)\b|\?$""")
        private val CODE_ACTION = Regex("""(?i)(?:^|\b(?:and|then|also|please|tolong|lalu|kemudian|serta|help me|bantu saya|bantu aku|saya ingin kamu|aku ingin kamu|can you|could you|i need you to|i want you to)\b)\s*(?:to\s+)?(?:implement|write|create|build|generate|add|change|modify|update|fix|repair|refactor|implementasikan|buatkan|buat|tulis|tambahkan|ubah|perbaiki|betulkan|perbarui|bangun)\b""")
        private val CODE_TARGET = Regex("""(?i)\b(kode|code|coding|program|programming|source file|file kotlin|file python|fungsi|function|class|method|modul|module|script|api|endpoint|fitur|komponen|aplikasi|app)\b""")
        private val EXPLAIN = Regex("""(?i)\b(explain|describe|what is|what does|how does|why does|jelaskan|terangkan|apa itu|apa fungsi|bagaimana cara kerja|mengapa|kenapa|tinjau|ulas|audit|analy[sz]e)\b""")
        private val REVIEW_ONLY = Regex("""(?i)\b(review|audit|analy[sz]e|debug|inspect|explain|jelaskan|analisis|periksa|tinjau|ulas|diagnosis|diagnose)\b""")
        private val TARGET_PATH = Regex("""(?i)(?:^|\s)(?:src|app|lib|scripts)/[\w./-]+""")
        private const val MAX_INPUT_CHARS = 3400
        private const val MAX_OUTPUT_CHARS = 12000
        private const val MAX_QUOTE_CHARS = 1200
        private const val MAX_KNOWLEDGE_MATCHES = 2
        private const val MAX_SUMMARY_SENTENCES = 3
        private const val MAX_ACTIONS = 5
        private val STOP_WORDS = setOf("yang", "dan", "atau", "dari", "untuk", "dengan", "pada", "dalam", "adalah", "akan", "bisa", "dapat", "agar", "ini", "itu", "saya", "aku", "kamu", "anda", "the", "and", "for", "with", "from", "that", "this", "are", "was", "were", "have", "has", "into", "about", "what", "when", "where", "which", "who")
    }
}
