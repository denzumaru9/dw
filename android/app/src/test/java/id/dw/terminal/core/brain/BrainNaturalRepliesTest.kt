package id.dw.terminal.core.brain

import java.time.LocalDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrainNaturalRepliesTest {
    private val brain = BrainConversationEngine()
    private val now = LocalDateTime.of(2026, 12, 29, 8, 5)

    @Test fun everydayTalkAnswersWithoutAskingForClarification() {
        for (text in listOf("Halo DW", "Apa kabar?", "Selamat pagi", "Makasih ya", "Aku lagi capek", "Nama saya Budi", "2 + 2", "Buatkan saya pantun")) {
            assertFalse(text, brain.understand(text).needsClarification)
            assertFalse(text, brain.reply(text).contains("ID klarifikasi"))
        }
    }

    @Test fun localDateTimeDoesNotUseTheInternet() {
        assertFalse(brain.requiresInternet("Hari ini tanggal berapa?"))
        assertEquals("Hari ini Selasa, 29 Desember 2026, menurut kalender HP ini.", BrainNaturalReplies.answer("Hari ini tanggal berapa?", now = now))
        assertEquals("Sekarang pukul 08.05 menurut jam HP ini.", BrainNaturalReplies.answer("Jam berapa sekarang?", now = now))
    }

    @Test fun arithmeticRespectsPrecedenceAndIndonesianNumbers() {
        assertEquals("Hasilnya 33.", BrainNaturalReplies.answer("Berapa 12 + 7 x 3?"))
        assertEquals("Hasilnya 1002,5.", BrainNaturalReplies.answer("1.000 tambah 2,5"))
        assertEquals("Tidak bisa dibagi dengan nol.", BrainNaturalReplies.answer("5 / 0"))
        assertNull(BrainNaturalReplies.answer("versi 1.2"))
    }

    @Test fun definitionsComparisonsAndFollowUpsStayShort() {
        assertTrue(brain.reply("Halo DW, apa itu SQLite?").startsWith("SQLite adalah"))
        val compared = brain.reply("Apa perbedaan queue dan stack?")
        assertTrue(compared.contains("FIFO") && compared.contains("LIFO"))
        val history = listOf(BrainConversationEngine.Turn("Apa itu algoritma?", "..."))
        assertTrue(brain.reply("Contohnya?", history).startsWith("Contohnya mencari nama"))
        assertNull(BrainNaturalReplies.answer("Jelaskan kenapa SQLite saya terkunci"))
    }

    @Test fun nameIsRecalledFromRecentTurnsOnly() {
        val history = listOf(BrainConversationEngine.Turn("Nama saya Budi", "Salam kenal, Budi!"))
        assertEquals("Nama kamu Budi.", brain.reply("Siapa nama saya?", history))
    }

    @Test fun unknownFactsAreAdmittedInsteadOfInvented() {
        val reply = brain.reply("Siapa juara dunia catur tahun 1921?")
        assertTrue(reply.startsWith("Maaf, saya belum punya pengetahuan"))
    }

    @Test fun askingAboutDwCoreIsNotAnsweredWithTheIdentityLine() {
        assertTrue(brain.reply("Apa itu DW Core?").startsWith("DW Core adalah"))
    }
}
