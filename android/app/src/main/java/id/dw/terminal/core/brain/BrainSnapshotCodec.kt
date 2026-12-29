package id.dw.terminal.core.brain

import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.DataOutputStream
import java.nio.charset.StandardCharsets
import java.util.Base64

/**
 * Bounded, versioned snapshot codec for the phone Core. The caller encrypts the
 * encoded value with task-specific Android Keystore AAD before SQLite persistence.
 */
object BrainSnapshotCodec {
    private const val VERSION = 1
    private const val MAX_OBJECTIVES = 9
    private const val MAX_EVIDENCE = 16
    private const val MAX_BYTES = 64 * 1024

    fun encode(snapshot: ObjectiveSnapshot): String {
        require(snapshot.records.size <= MAX_OBJECTIVES) { "Brain snapshot has too many objectives." }
        require(snapshot.records.map { it.objective.id }.toSet().size == snapshot.records.size) {
            "Brain snapshot contains duplicate objective IDs."
        }
        val bytes = ByteArrayOutputStream().use { buffer ->
            DataOutputStream(buffer).use { output ->
                output.writeInt(VERSION)
                output.writeInt(snapshot.records.size)
                snapshot.records.forEach { record ->
                    val objective = record.objective
                    writeString(output, objective.id, 96)
                    writeString(output, objective.title, 300)
                    writeString(output, objective.description, 4000)
                    writeString(output, objective.risk, 16)
                    writeString(output, record.state.wireValue, 24)
                    writeStrings(output, objective.acceptance, 32, 300)
                    writeStrings(output, objective.dependsOn, MAX_OBJECTIVES, 96)
                    writeStrings(output, objective.taskIds, 8, 96)
                    require(record.evidence.size <= MAX_EVIDENCE) { "Brain snapshot evidence exceeds its bound." }
                    output.writeInt(record.evidence.size)
                    record.evidence.forEach { fact ->
                        writeString(output, fact.criterion, 300)
                        writeString(output, fact.source, 1000)
                        writeString(output, fact.sha256, 64)
                        writeString(output, fact.verifier, 200)
                        output.writeBoolean(fact.passed)
                    }
                }
            }
            buffer.toByteArray()
        }
        require(bytes.size <= MAX_BYTES) { "Brain snapshot exceeds its encoded size bound." }
        return Base64.getEncoder().encodeToString(bytes)
    }

    fun decode(encoded: String): ObjectiveSnapshot {
        require(encoded.isNotBlank() && encoded.length <= ((MAX_BYTES + 2) / 3) * 4) {
            "Brain snapshot encoding is empty or too large."
        }
        val bytes = try {
            Base64.getDecoder().decode(encoded)
        } catch (_: IllegalArgumentException) {
            throw IllegalArgumentException("Brain snapshot encoding is invalid.")
        }
        require(bytes.isNotEmpty() && bytes.size <= MAX_BYTES) { "Brain snapshot bytes are invalid." }
        return DataInputStream(ByteArrayInputStream(bytes)).use { input ->
            require(input.readInt() == VERSION) { "Unsupported Brain snapshot version." }
            val count = input.readInt()
            require(count in 0..MAX_OBJECTIVES) { "Brain snapshot objective count is invalid." }
            val records = List(count) {
                val id = readString(input, 96)
                val title = readString(input, 300)
                val description = readString(input, 4000)
                val risk = readString(input, 16)
                val stateWire = readString(input, 24)
                val state = ObjectiveState.entries.firstOrNull { it.wireValue == stateWire }
                    ?: throw IllegalArgumentException("Unknown Brain objective state.")
                val acceptance = readStrings(input, 32, 300)
                val dependencies = readStrings(input, MAX_OBJECTIVES, 96)
                val taskIds = readStrings(input, 8, 96)
                val objective = BrainObjective(
                    id = id,
                    title = title,
                    description = description,
                    acceptance = acceptance,
                    dependsOn = dependencies,
                    risk = risk,
                    taskIds = taskIds
                )
                val evidenceCount = input.readInt()
                require(evidenceCount in 0..MAX_EVIDENCE) { "Brain snapshot evidence count is invalid." }
                val evidence = List(evidenceCount) {
                    BrainEvidence(
                        criterion = readString(input, 300),
                        source = readString(input, 1000),
                        sha256 = readString(input, 64),
                        verifier = readString(input, 200),
                        passed = input.readBoolean()
                    )
                }
                ObjectiveRecord(objective, state, evidence)
            }
            require(input.available() == 0) { "Brain snapshot contains trailing data." }
            require(records.map { it.objective.id }.toSet().size == records.size) {
                "Brain snapshot contains duplicate objective IDs."
            }
            ObjectiveSnapshot(records)
        }
    }

    private fun writeStrings(
        output: DataOutputStream,
        values: List<String>,
        maxCount: Int,
        maxChars: Int
    ) {
        require(values.size <= maxCount)
        output.writeInt(values.size)
        values.forEach { writeString(output, it, maxChars) }
    }

    private fun readStrings(input: DataInputStream, maxCount: Int, maxChars: Int): List<String> {
        val count = input.readInt()
        require(count in 0..maxCount) { "Brain snapshot list size is invalid." }
        return List(count) { readString(input, maxChars) }
    }

    private fun writeString(output: DataOutputStream, value: String, maxChars: Int) {
        require(value.length <= maxChars) { "Brain snapshot field exceeds its character bound." }
        val bytes = value.toByteArray(StandardCharsets.UTF_8)
        require(bytes.size <= maxChars * 4) { "Brain snapshot field exceeds its byte bound." }
        output.writeInt(bytes.size)
        output.write(bytes)
    }

    private fun readString(input: DataInputStream, maxChars: Int): String {
        val size = input.readInt()
        require(size in 0..(maxChars * 4)) { "Brain snapshot field size is invalid." }
        val bytes = ByteArray(size)
        input.readFully(bytes)
        val value = String(bytes, StandardCharsets.UTF_8)
        require(value.toByteArray(StandardCharsets.UTF_8).contentEquals(bytes)) {
            "Brain snapshot contains invalid UTF-8."
        }
        require(value.length <= maxChars) { "Brain snapshot field exceeds its character bound." }
        return value
    }
}
