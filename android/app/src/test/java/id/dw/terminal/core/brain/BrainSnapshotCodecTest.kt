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

    @Test fun encodedAcceptedSnapshotCanBeRestoredOnlyWithVerifiedEvidence() {
        val digest = "c".repeat(64)
        val original = BrainObjectiveEngine(
            listOf(BrainObjective("verified", "Verified", acceptance = listOf("done"))),
            evidenceVerifier = { it.sha256 == digest && it.verifier == "trusted" }
        )
        original.activate("verified")
        original.accept(
            "verified",
            listOf(BrainEvidence("done", "local:test", digest, "trusted"))
        )
        val restored = BrainObjectiveEngine(
            evidenceVerifier = { it.sha256 == digest && it.verifier == "trusted" }
        )
        restored.restore(BrainSnapshotCodec.decode(BrainSnapshotCodec.encode(original.snapshot())))
        assertEquals(ObjectiveState.ACCEPTED, restored.get("verified").state)

        val rejected = BrainObjectiveEngine(evidenceVerifier = { false })
        assertThrows(IllegalArgumentException::class.java) {
            rejected.restore(BrainSnapshotCodec.decode(BrainSnapshotCodec.encode(original.snapshot())))
        }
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
