package id.dw.terminal.core.brain

import java.math.BigDecimal
import java.math.MathContext
import java.time.LocalDateTime
import java.util.Locale

/**
 * Deterministic everyday Indonesian replies: small talk, local date/time, arithmetic,
 * short definitions and follow-ups. No model, network or side effect is involved.
 * Anything it does not recognise returns null so the caller can stay honest.
 */
object BrainNaturalReplies {
    private data class Term(val names: List<String>, val short: String, val more: String)

    private val terms = listOf(
        Term(listOf("sqlite"), "SQLite adalah database kecil yang berjalan langsung di dalam aplikasi dan menyimpan datanya dalam satu file, tanpa server terpisah.",
            "Karena menyatu dengan aplikasi, SQLite cocok untuk data lokal di HP. Datanya disusun dalam tabel, dibaca dengan SQL, dan perubahan dibungkus transaksi supaya tidak setengah tersimpan."),
        Term(listOf("database", "basis data"), "Database adalah tempat menyimpan data secara teratur supaya mudah dicari, diubah, dan dijaga konsistensinya.",
            "Contohnya daftar pelanggan dan pesanan yang disimpan dalam tabel yang saling terhubung. Indeks mempercepat pencarian, sedangkan transaksi menjaga perubahan tetap utuh."),
        Term(listOf("sql"), "SQL adalah bahasa untuk bertanya dan mengubah data di database relasional.",
            "Perintah dasarnya SELECT untuk membaca, INSERT untuk menambah, UPDATE untuk mengubah, dan DELETE untuk menghapus."),
        Term(listOf("algoritma", "algorithm"), "Algoritma adalah urutan langkah yang jelas untuk menyelesaikan suatu masalah.",
            "Contohnya mencari nama di daftar yang sudah urut: buka bagian tengah, lalu buang separuh yang tidak mungkin, dan ulangi sampai ketemu."),
        Term(listOf("struktur data", "data structure"), "Struktur data adalah cara menyusun data di program supaya mudah dipakai, misalnya daftar, antrean, tumpukan, dan peta kunci-nilai.",
            "Pilihannya tergantung kebutuhan: daftar untuk urutan, peta untuk mencari berdasarkan kunci, antrean untuk giliran, dan tumpukan untuk membatalkan langkah terakhir."),
        Term(listOf("queue", "antrean"), "Queue atau antrean mengeluarkan data yang masuk paling dulu lebih dulu (FIFO).",
            "Seperti antrean kasir. Di program, queue dipakai untuk mengatur giliran tugas."),
        Term(listOf("stack", "tumpukan"), "Stack atau tumpukan mengeluarkan data yang masuk paling akhir lebih dulu (LIFO).",
            "Seperti tumpukan piring. Fitur undo biasanya memakai cara ini."),
        Term(listOf("api"), "API adalah aturan supaya satu program bisa meminta data atau layanan dari program lain.",
            "Contohnya aplikasi cuaca mengirim permintaan ke server, lalu server membalas dengan data dalam format yang sudah disepakati."),
        Term(listOf("android"), "Android adalah sistem operasi untuk HP dan perangkat lain, dikembangkan oleh Google.",
            "Aplikasinya umumnya ditulis dengan Kotlin atau Java dan harus meminta izin sebelum memakai fitur sensitif seperti kamera."),
        Term(listOf("kotlin"), "Kotlin adalah bahasa pemrograman ringkas yang menjadi pilihan utama untuk membuat aplikasi Android.",
            "Kotlin bisa bekerja bersama kode Java dan membantu mencegah error akibat nilai kosong."),
        Term(listOf("enkripsi", "encryption"), "Enkripsi mengubah data menjadi bentuk acak yang hanya bisa dibaca dengan kunci yang benar.",
            "Di Android, kunci bisa dijaga oleh Keystore sehingga aplikasi tidak perlu menyimpannya sebagai teks biasa."),
        Term(listOf("internet"), "Internet adalah jaringan besar yang menghubungkan komputer dan perangkat di seluruh dunia.",
            "Data dipecah menjadi paket, dikirim lewat banyak perantara, lalu disusun lagi di tujuan."),
        Term(listOf("bug"), "Bug adalah kesalahan pada program yang membuatnya berperilaku tidak sesuai harapan.",
            "Cara mencarinya: ulangi masalahnya, cari titik pertama hasilnya menyimpang, perbaiki penyebabnya, lalu tambahkan tes supaya tidak terulang.")
    )

    private val followUps = setOf(
        "jelaskan lebih lanjut", "jelaskan lagi", "lebih detail", "lebih lengkap", "maksudnya", "maksudnya apa",
        "contohnya", "contohnya apa", "kasih contoh", "terus", "lalu", "tell me more"
    )
    private val days = listOf("Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu")
    private val months = listOf("Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember")
    private val creative = Regex("""^(tolong |bisa |coba )?(buatkan|buat|tulis|tuliskan|bikin|bikinkan|karang)( saya| aku)? .*\b(pantun|puisi|cerita|dongeng|resep|lagu|surat|ucapan|karangan)\b.*""")

    /** DW's own short Indonesian texts, also used to train the on-device writer. */
    fun corpus(): List<String> = terms.flatMap { listOf(it.short, it.more) }

    fun isCreativeRequest(input: String) = creative.matches(clean(input))

    fun answer(
        input: String,
        recentTurns: List<BrainConversationEngine.Turn> = emptyList(),
        now: LocalDateTime = LocalDateTime.now()
    ): String? {
        val q = BrainLanguage.normalize(clean(input))
        // Reasoning needs the whole message; only afterwards may it be split between specialists.
        BrainLogic.solve(q)?.let { return it }
        single(q, recentTurns, now)?.let { return it }
        return compound(q, recentTurns, now)
    }

    /** Routes each part of a multi-part request to its specialist (clock, calculator, definitions). */
    private fun compound(q: String, recentTurns: List<BrainConversationEngine.Turn>, now: LocalDateTime): String? {
        val parts = q.split(Regex("""\s*(?:\?|;| lalu | kemudian | terus | dan juga | serta |, dan | dan (?=berapa |jam berapa|hari |tanggal |apa itu |jelaskan ))\s*"""))
            .map { it.trim().trim(',', '.').trim() }.filter { it.isNotEmpty() }
        if (parts.size !in 2..6) return null
        val answers = parts.map { single(BrainLanguage.normalize(it), recentTurns, now) }
        if (answers.count { it != null } < 2) return null
        return parts.indices.joinToString("\n") { i ->
            "${i + 1}. " + (answers[i] ?: "Bagian \"${parts[i].take(80)}\" belum bisa saya jawab.")
        }
    }

    private fun single(input: String, recentTurns: List<BrainConversationEngine.Turn>, now: LocalDateTime): String? {
        var q = input
        // "Halo DW, apa itu SQLite?" must answer the question, not only greet back.
        val greeting = Regex("""^(hai|halo|hello|hi|hey)( dw)?[,.! ]+(?=\S)""").find(q)
        if (greeting != null && q.substring(greeting.range.last + 1) != "dw") q = q.substring(greeting.range.last + 1)

        when {
            q.matches(Regex("""(hai|halo|hello|hi|hey|permisi|assalamualaikum)( dw)?""")) ->
                return (if (q.startsWith("assalamualaikum")) "Waalaikumsalam! " else "Halo! ") + "Ada yang bisa saya bantu?"
            q.matches(Regex("""(selamat )?(pagi|siang|sore|malam)( dw)?""")) ->
                return "Selamat ${Regex("pagi|siang|sore|malam").find(q)!!.value}! Ada yang bisa saya bantu?"
            q.matches(Regex("""(apa kabar|gimana kabar(mu| kamu)?|bagaimana kabar(mu| kamu)?|how are you)( dw| hari ini)?""")) ->
                return "Baik, siap membantu. Kamu sendiri bagaimana?"
            q.matches(Regex("""(terima ?kasih|makasih|thanks|thank you)( ya| banyak| dw| ya dw)?""")) ->
                return "Sama-sama! Kalau ada lagi, tanya saja."
            q.matches(Regex("""(oke|ok|baik|sip|siap|mantap|bagus|keren)( ya| deh| dw| terima kasih| makasih)?""")) ->
                return "Siap. Ada lagi yang mau dibahas?"
            q.matches(Regex("""(dadah|bye|sampai jumpa|selamat tinggal)( dw)?""")) -> return "Sampai jumpa!"
            q.matches(Regex("""(siapa (yang )?(membuat|buat|pencipta)(mu| kamu)?|kamu dibuat (oleh )?siapa)""")) ->
                return "Saya DW, asisten yang berjalan di HP ini sebagai bagian dari proyek DW milik Owner. Saya tidak memakai AI eksternal."
            q.matches(Regex("""(kamu )?(bisa bantu( saya| aku)?|bantu (saya|aku)( dong)?|bisa bantu apa( saja)?|kamu bisa apa( saja)?)""")) ->
                return "Bisa. Saya bisa ngobrol ringan, menjelaskan istilah teknis dasar, menghitung, memberi tahu jam dan tanggal, mengingat catatan (/remember), dan memeriksa source atau log."
            q.matches(Regex("""(saya|aku) (lagi |sedang )?(capek|lelah|sedih|stres|stress|pusing|bosan)( banget| sekali| nih)?""")) ->
                return "Wah, kedengarannya berat. Mau cerita apa yang bikin begitu, atau mau istirahat sebentar dulu?"
        }

        dateTime(q, now)?.let { return it }
        arithmetic(q)?.let { return it }
        name(q, recentTurns)?.let { return it }

        if (q in followUps) {
            val topic = recentTurns.asReversed().firstNotNullOfOrNull { turn -> definedTerms(clean(turn.userText)) }
            if (topic != null) return topic.joinToString("\n\n") { it.more }
        }
        definedTerms(q)?.let { found -> return found.joinToString("\n\n") { it.short } }

        if (creative.matches(q)) return "Maaf, saya belum bisa mengarang teks seperti itu. Saya bekerja dengan aturan dan pengetahuan yang tersimpan, bukan model generatif."
        return null
    }

    /** Only pure definition or comparison questions; longer questions are not answered with a definition. */
    private fun definedTerms(q: String): List<Term>? {
        val comparison = Regex("""^(?:apa )?(?:perbedaan|beda|bedanya)(?: antara)? (.+?) (?:dan|dengan|sama) (.+)$""").find(q)
        if (comparison != null) {
            val found = comparison.groupValues.drop(1).map(::term)
            return if (found.any { it == null }) null else found.filterNotNull()
        }
        val subject = Regex("""^(?:apa itu|apa sih|apakah itu|jelaskan(?: tentang| apa itu)?|terangkan|pengertian|definisi|what is) (.+)$""")
            .find(q)?.groupValues?.get(1)
            ?: Regex("""^(.+?) (?:itu apa|adalah apa|apaan)$""").find(q)?.groupValues?.get(1)
            ?: return null
        return term(subject)?.let(::listOf)
    }

    private fun term(raw: String): Term? {
        val name = raw.replace(Regex("""\b(itu|sih|dong|ya|dw)\b"""), "").trim()
        return terms.firstOrNull { name in it.names }
    }

    private fun dateTime(q: String, now: LocalDateTime): String? {
        val day = days[now.dayOfWeek.value - 1]
        val date = "${now.dayOfMonth} ${months[now.monthValue - 1]} ${now.year}"
        return when {
            q.matches(Regex("""(sekarang )?(jam|pukul) berapa( sekarang| ini| saat ini)?|what time is it""")) ->
                "Sekarang pukul %02d.%02d menurut jam HP ini.".format(Locale.ROOT, now.hour, now.minute)
            q.matches(Regex("""(hari|tanggal) (apa|berapa) (ini|sekarang|hari ini)( saat ini)?|(sekarang|hari ini) (hari|tanggal) (apa|berapa)( ya)?""")) ->
                "Hari ini $day, $date, menurut kalender HP ini."
            q.matches(Regex("""(sekarang )?(bulan|tahun) (apa|berapa)( sekarang| ini)?""")) ->
                "Sekarang ${months[now.monthValue - 1]} ${now.year}."
            else -> null
        }
    }

    private fun name(q: String, recentTurns: List<BrainConversationEngine.Turn>): String? {
        val introduction = Regex("""^(?:nama saya|namaku|nama aku) (?!siapa)([\p{L}][\p{L} '.-]{0,40})$""")
        introduction.find(q)?.let { return "Salam kenal, ${titleCase(it.groupValues[1])}!" }
        if (!q.matches(Regex("""(siapa nama(ku| saya| aku)|nama(ku| saya| aku) siapa)"""))) return null
        val known = recentTurns.asReversed().firstNotNullOfOrNull { introduction.find(clean(it.userText)) }
        return known?.let { "Nama kamu ${titleCase(it.groupValues[1])}." }
            ?: "Saya tidak menemukannya di percakapan terakhir. Simpan dengan /remember nama saya ... supaya bisa dicari dengan /recall."
    }

    private fun arithmetic(q: String): String? {
        var expression = q.removePrefix("berapa ").removePrefix("hitung ").removePrefix("berapakah ")
            .removePrefix("hasil dari ").removeSuffix(" berapa").removeSuffix("=").trim()
        expression = expression.replace(Regex("""\b(ditambah|tambah)\b"""), "+")
            .replace(Regex("""\b(dikurangi|dikurang|kurang)\b"""), "-")
            .replace(Regex("""\b(dikalikan|dikali|kali)\b"""), "*")
            .replace(Regex("""\b(dibagi|bagi)\b"""), "/")
            .replace('×', '*').replace('÷', '/')
            .replace(Regex("""\s*(%|persen)\s*dari\s*"""), "/100*")
            .replace(Regex("""(?<=\d)\s*[x:]\s*(?=[\d(])"""), "*")
            .replace(Regex("""\d{1,3}(\.\d{3})+(?!\d)""")) { it.value.replace(".", "") }
            .replace(Regex("""(?<=\d),(?=\d)"""), ".")
            .replace(" ", "")
        if (expression.length > 100 || !expression.matches(Regex("""[\d.+\-*/()]+""")) ||
            !expression.matches(Regex(""".*\d\)*[+\-*/]\(*-?\d.*"""))) return null
        return try {
            val value = Parser(expression).parse()
            "Hasilnya " + value.stripTrailingZeros().toPlainString().replace('.', ',') + "."
        } catch (_: DivisionByZero) {
            "Tidak bisa dibagi dengan nol."
        } catch (_: RuntimeException) {
            null
        }
    }

    private class DivisionByZero : RuntimeException()

    private class Parser(private val text: String) {
        private var at = 0
        fun parse(): BigDecimal = sum().also { require(at == text.length) }
        private fun sum(): BigDecimal {
            var value = product()
            while (at < text.length && text[at] in "+-") {
                val op = text[at++]
                val right = product()
                value = if (op == '+') value.add(right) else value.subtract(right)
            }
            return value
        }
        private fun product(): BigDecimal {
            var value = factor()
            while (at < text.length && text[at] in "*/") {
                val op = text[at++]
                val right = factor()
                value = if (op == '*') value.multiply(right, MathContext.DECIMAL64) else {
                    if (right.signum() == 0) throw DivisionByZero()
                    value.divide(right, MathContext.DECIMAL64)
                }
            }
            return value
        }
        private fun factor(): BigDecimal {
            if (text[at] == '-') { at++; return factor().negate() }
            if (text[at] == '(') {
                at++
                val value = sum()
                require(text[at++] == ')')
                return value
            }
            val start = at
            while (at < text.length && (text[at].isDigit() || text[at] == '.')) at++
            return BigDecimal(text.substring(start, at))
        }
    }

    private fun titleCase(value: String) = value.split(' ').joinToString(" ") { it.replaceFirstChar(Char::uppercase) }

    private fun clean(value: String) = value.lowercase(Locale.ROOT).replace(Regex("\\s+"), " ")
        .trim().trimEnd('?', '!', '.', ' ')
}
