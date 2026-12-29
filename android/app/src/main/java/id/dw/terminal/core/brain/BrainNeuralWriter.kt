package id.dw.terminal.core.brain

import java.util.Locale
import kotlin.math.exp
import kotlin.math.sqrt
import kotlin.random.Random

/**
 * Experimental neural text generator written entirely in Kotlin. A small word-level
 * network (embedding, one tanh layer, softmax) is trained on this phone from DW's own
 * Indonesian texts and matching Owner notes. No pretrained weights, library or network.
 * The corpus is tiny, so output may be wrong or muddled and is always labelled as such.
 */
object BrainNeuralWriter {
    private val command = Regex("""^(?:/karang|(?:tolong )?(?:karang|karangkan|(?:buat|buatkan|tulis|tuliskan) (?:saya )?karangan))(?: (?:tentang|soal|mengenai))?(?:\s+(.*))?$""")
    private val ignored = setOf("yang", "dan", "atau", "di", "ke", "dari", "untuk", "itu", "ini", "tentang", "dengan", "dw")
    private var cached: Pair<List<String>, Network>? = null

    // Keep on-device training and sampling suitable for low-memory Android phones.
    internal const val MAX_TRAINING_STEPS = 4_000
    internal const val MAX_VOCABULARY = 320
    internal const val MAX_GENERATED_CANDIDATES = 12
    internal const val MAX_GENERATED_TOKENS = 24

    /** The requested topic, or null when the input is not a writing request. */
    fun topic(input: String): String? = command.find(input.trim().lowercase(Locale.ROOT).trimEnd('.', '?', '!'))
        ?.let { it.groupValues[1].trim() }

    @Synchronized
    fun write(topic: String, texts: List<String>, seed: Int = 0, cancelled: () -> Boolean = { false }): String {
        if (topic.isBlank()) return "Tulis topiknya, misalnya: /karang sqlite"
        val sentences = sentences(texts)
        val wanted = words(topic).filter { it !in ignored }.toSet()
        val vocabulary = sentences.flatten().toSet()
        if (wanted.none { it in vocabulary }) {
            return "Saya belum punya bahan tentang \"${topic.take(80)}\". Jaringan saya hanya belajar dari teks bawaan DW " +
                "dan catatanmu, jadi simpan dulu bahannya dengan /remember lalu coba lagi."
        }
        val key = sentences.map { it.joinToString(" ") }
        val network = cached?.takeIf { it.first == key }?.second
            ?: Network(sentences, cancelled).also { cached = key to it }
        val random = Random(seed)
        // Prefer sentences that open on the topic, then the best of several free samples.
        val openings = sentences.filter { s -> s.any { it in wanted } }.map { it.take(1) }.distinct().shuffled(random)
        val candidates = (0 until MAX_GENERATED_CANDIDATES)
            .map { network.sample(openings[it % openings.size], random) }
            .filter { it.size >= 5 && it.last() == "." }.distinct()
            .sortedByDescending { s -> wanted.count { it in s } * 10 + if (s.joinToString(" ") in key) 0 else 1 }
        val chosen = candidates.filter { s -> s.any { it in wanted } }.take(3)
        if (chosen.isEmpty()) return "Jaringan kecil saya belum berhasil menyusun kalimat tentang itu. Coba topik lain."
        val text = chosen.joinToString(" ") { s ->
            s.joinToString(" ").replace(Regex(" ([.,])"), "$1").replaceFirstChar(Char::uppercase)
        }
        return "$text\n\n(Karangan eksperimen dari jaringan saraf kecil di HP ini. Bisa keliru, jangan dianggap fakta.)"
    }

    private fun words(value: String) = Regex("""[\p{L}\p{N}][\p{L}\p{N}-]*|[.,]""")
        .findAll(value.lowercase(Locale.ROOT)).map { it.value }.toList()

    private fun sentences(texts: List<String>) = texts
        .flatMap { it.lines().filterNot { line -> line.startsWith("[") } }
        .flatMap { it.split(Regex("(?<=[.!?])\\s+")) }
        .map { words(it).filter { w -> w != "." }.take(40) + "." }
        .filter { it.size >= 5 }.distinct().take(250)

    private class Network(sentences: List<List<String>>, cancelled: () -> Boolean) {
        // Index 0 is both sentence start and the slot for words outside the vocabulary.
        private val tokens = listOf("") + sentences.flatten().groupingBy { it }.eachCount()
            .entries.sortedByDescending { it.value }.take(BrainNeuralWriter.MAX_VOCABULARY).map { it.key }
        private val ids = tokens.withIndex().associate { it.value to it.index }
        private val init = Random(7)
        private fun matrix(rows: Int, columns: Int, scale: Float) =
            Array(rows) { FloatArray(columns) { (init.nextFloat() - 0.5f) * scale } }
        private val embedding = matrix(tokens.size, EMBEDDING, 0.2f)
        private val inputWeights = matrix(HIDDEN, CONTEXT * EMBEDDING, 2f / sqrt((CONTEXT * EMBEDDING).toFloat()))
        private val hiddenBias = FloatArray(HIDDEN)
        private val outputWeights = matrix(tokens.size, HIDDEN, 0.1f)
        private val outputBias = FloatArray(tokens.size)

        init {
            val examples = sentences.flatMap { sentence ->
                val s = sentence.map { ids[it] ?: 0 }
                s.indices.map { i -> context(s.subList(0, i)) to s[i] }
            }
            val order = examples.indices.toMutableList()
            val totalSteps = minOf(BrainNeuralWriter.MAX_TRAINING_STEPS, examples.size * 8).coerceAtLeast(1)
            for (step in 0 until totalSteps) {
                if (step % 100 == 0 && cancelled()) {
                    throw java.util.concurrent.CancellationException("Training cancelled.")
                }
                if (step % order.size == 0) order.shuffle(init)
                val progress = step.toFloat() / totalSteps
                val rate = 0.12f * (1f - 0.8f * progress)
                val example = examples[order[step % order.size]]
                train(example.first, example.second, rate)
            }
        }

        private fun context(previous: List<Int>) = IntArray(CONTEXT) { previous.getOrElse(previous.size - CONTEXT + it) { 0 } }

        private fun forward(context: IntArray, x: FloatArray, hidden: FloatArray): FloatArray {
            for (c in 0 until CONTEXT) embedding[context[c]].copyInto(x, c * EMBEDDING)
            for (h in 0 until HIDDEN) {
                var sum = hiddenBias[h]
                val row = inputWeights[h]
                for (i in x.indices) sum += row[i] * x[i]
                hidden[h] = kotlin.math.tanh(sum)
            }
            val p = FloatArray(tokens.size)
            var max = -Float.MAX_VALUE
            for (v in p.indices) {
                var sum = outputBias[v]
                val row = outputWeights[v]
                for (h in 0 until HIDDEN) sum += row[h] * hidden[h]
                p[v] = sum
                if (sum > max) max = sum
            }
            var total = 0f
            for (v in p.indices) { p[v] = exp(p[v] - max); total += p[v] }
            for (v in p.indices) p[v] /= total
            return p
        }

        private fun train(context: IntArray, target: Int, rate: Float) {
            val x = FloatArray(CONTEXT * EMBEDDING)
            val hidden = FloatArray(HIDDEN)
            val p = forward(context, x, hidden)
            val back = FloatArray(HIDDEN)
            for (v in p.indices) {
                val error = p[v] - if (v == target) 1f else 0f
                // Words that are already predicted as unlikely barely change; skipping them saves time.
                if (error < 0.001f && error > -0.001f) continue
                val row = outputWeights[v]
                for (h in 0 until HIDDEN) { back[h] += error * row[h]; row[h] -= rate * error * hidden[h] }
                outputBias[v] -= rate * error
            }
            val inputGradient = FloatArray(x.size)
            for (h in 0 until HIDDEN) {
                val gradient = back[h] * (1f - hidden[h] * hidden[h])
                val row = inputWeights[h]
                for (i in x.indices) { inputGradient[i] += gradient * row[i]; row[i] -= rate * gradient * x[i] }
                hiddenBias[h] -= rate * gradient
            }
            for (c in 0 until CONTEXT) {
                val row = embedding[context[c]]
                for (e in 0 until EMBEDDING) row[e] -= rate * inputGradient[c * EMBEDDING + e]
            }
        }

        fun sample(opening: List<String>, random: Random): List<String> {
            val output = opening.toMutableList()
            val history = opening.map { ids[it] ?: 0 }.toMutableList()
            val x = FloatArray(CONTEXT * EMBEDDING)
            val hidden = FloatArray(HIDDEN)
            while (output.size < BrainNeuralWriter.MAX_GENERATED_TOKENS && output.last() != ".") {
                val p = forward(context(history), x, hidden)
                // Temperature below 1 over the five likeliest words keeps sentences readable.
                val top = (1 until p.size).sortedByDescending { p[it] }.take(5)
                val weights = top.map { p[it] * p[it] }
                var draw = random.nextFloat() * weights.sum()
                var next = top.first()
                for (i in top.indices) { draw -= weights[i]; if (draw <= 0f) { next = top[i]; break } }
                history += next
                output += tokens[next]
            }
            return output
        }

        private companion object {
            const val CONTEXT = 3
            const val EMBEDDING = 20
            const val HIDDEN = 48
        }
    }
}
