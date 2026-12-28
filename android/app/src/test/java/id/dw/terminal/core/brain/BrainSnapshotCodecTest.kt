package id.dw.terminal.core.brain

import org.junit.Assert.*
import org.junit.Test

class BrainSnapshotCodecTest {
    @Test fun roundTripsObjectiveDependenciesEvidenceAndUnicode() {
        val snapshot = ObjectiveSnapshot(
            listOf(
                ObjectiveRecord(
                    BrainObjective(
                        id = "first",
                        title = "Analisis",
                        description = "Ringkas data lokal",
                        acceptance = listOf("verified"),
                        risk = "normal",
                        taskIds = listOf("task-123")
                    ),
                    ObjectiveState.ACCEPTED,
                    listOf(
                        BrainEvidence(
                            criterion = "verified",
                            source = "inference.local:generate",
                            sha256 = "a".repeat(64),
                            verifier = "dw.task-evidence.v1"
                        )
                    )
                ),
                ObjectiveRecord(
                    BrainObjective(
                        id = "second",
                        title = "Kesimpulan",
                        description = "Jawaban bahasa Indonesia: selesai ✓",
                        dependsOn = listOf("first"),
                        acceptance = listOf("checked"),
                        taskIds = listOf("task-123")
                    ),
                    ObjectiveState.ACTIVE
                )
            )
        )
        assertEquals(snapshot, BrainSnapshotCodec.decode(BrainSnapshotCodec.encode(snapshot)))
    }

    @Test fun preservesFailedEvidenceForAuditRoundTrip() {
        val snapshot = ObjectiveSnapshot(
            listOf(
                ObjectiveRecord(
                    BrainObjective("review", "Review"),
                    ObjectiveState.ACTIVE,
                    listOf(
                        BrainEvidence("check", "local:test", "b".repeat(64), "test", passed = false)
                    )
                )
            )
        )
        assertEquals(snapshot, BrainSnapshotCodec.decode(BrainSnapshotCodec.encode(snapshot)))
    }

    @Test fun rejectsMalformedAndOversizedSnapshots() {
        assertThrows(IllegalArgumentException::class.java) { BrainSnapshotCodec.decode("not-base64") }
        assertThrows(IllegalArgumentException::class.java) {
            BrainSnapshotCodec.encode(
                ObjectiveSnapshot(
                    (1..10).map { ObjectiveRecord(BrainObjective("objective-$it", "Objective $it")) }
                )
            )
        }
    }
}
