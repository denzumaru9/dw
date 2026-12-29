package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BrainCompositionTest {
    private val brain = BrainConversationEngine()

    @Test fun textRelationsMatchThePythonReference() {
        val titles = mapOf("design" to "Design", "build" to "Build API", "test" to "Test", "release" to "Release",
            "offline-mode" to "Offline mode", "cloud" to "Cloud sync")
        val lines = javaClass.classLoader!!.getResourceAsStream("text_relations.tsv")!!.bufferedReader().readLines()
        assertTrue(lines.size >= 20)
        for (line in lines) {
            val (statement, expected) = line.split("\t")
            val actual = BrainTextRelations.extract(titles, listOf(statement)).relations
                .joinToString(";") { "${it.kind}:${it.left}:${it.right}" }
            assertEquals(statement, expected, actual)
        }
    }

    @Test fun casualSpellingAndTyposAreUnderstood() {
        for (text in listOf("apaan sqlite", "jelasin databse dong", "apa itu algoritm", "gmn kabar km")) {
            assertTrue(text, BrainNaturalReplies.answer(text) != null)
        }
        assertEquals("nama saya lu", BrainLanguage.normalize("nama saya lu"))
        assertEquals("tunggal", BrainLanguage.normalize("tunggal"))
    }

    @Test fun chainedFactsAreReasonedOver() {
        assertEquals("Andi yang paling tinggi.", brain.reply("Andi lebih tinggi dari Budi. Budi lebih tinggi dari Cici. Siapa yang paling tinggi?"))
        assertEquals("Cici yang paling pendek.", brain.reply("Andi lebih tinggi dari Budi, Budi lebih tinggi dari Cici, siapa paling pendek?"))
        assertTrue(brain.reply("Andi lebih tua dari Budi. Cici lebih tua dari Budi. Siapa paling tua?").startsWith("Belum bisa"))
        assertTrue(brain.reply("A lebih besar dari B. B lebih besar dari A. Mana paling besar?").contains("bertentangan"))
        assertTrue(brain.reply("Semua kucing adalah mamalia. Semua mamalia adalah hewan. Miko adalah kucing. Apakah Miko hewan?").startsWith("Ya"))
        assertTrue(brain.reply("Semua kucing adalah hewan. Rex adalah anjing. Apakah Rex hewan?").startsWith("Belum bisa"))
        assertNull(BrainLogic.solve("saya suka kopi. apakah kamu suka"))
    }

    @Test fun multiPartRequestsGoToSeveralSpecialists() {
        val reply = brain.reply("Apa itu SQLite lalu berapa 20% dari 150?")
        assertTrue(reply, reply.startsWith("1. SQLite") && reply.contains("2. Hasilnya 30."))
    }
}
