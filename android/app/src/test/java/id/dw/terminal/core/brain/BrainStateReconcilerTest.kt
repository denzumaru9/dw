package id.dw.terminal.core.brain

import org.junit.Assert.*
import org.junit.Test

class BrainStateReconcilerTest {
    @Test fun reconcilesLatestTaskStatesAndCheckpointAcrossFullJournal() {
        val result = BrainStateReconciler().reconcile(listOf(
            BrainJournalEvent(1, "task_started", "task-a"),
            BrainJournalEvent(2, "task_started", "task-b"),
            BrainJournalEvent(3, "task_accepted", "task-a"),
            BrainJournalEvent(4, "pipeline_failed", "task-b"),
            BrainJournalEvent(5, "unified_brain_checkpoint")
        ))
        assertEquals(5, result.memoryEvents)
        assertEquals("unified_brain_checkpoint", result.latestEventKind)
        assertEquals(listOf("task-b"), result.blockedTasks)
        assertEquals(listOf("task-a"), result.acceptedTasks)
        assertTrue(result.unresolvedTasks.isEmpty())
        assertTrue(result.checkpointAvailable)
    }

    @Test fun laterEventsReplaceEarlierTaskState() {
        val result = BrainStateReconciler().reconcile(listOf(
            BrainJournalEvent(1, "task_started", "task-a"),
            BrainJournalEvent(2, "task_blocked", "task-a"),
            BrainJournalEvent(3, "task_started", "task-a")
        ))
        assertEquals(listOf("task-a"), result.unresolvedTasks)
        assertTrue(result.blockedTasks.isEmpty())
    }

    @Test fun rejectsNonMonotonicJournalSequences() {
        assertThrows(IllegalArgumentException::class.java) {
            BrainStateReconciler().reconcile(listOf(
                BrainJournalEvent(2, "task_started", "task-a"),
                BrainJournalEvent(2, "task_accepted", "task-a")
            ))
        }
    }

    @Test fun PythonParityDoesNotPromoteAndroidOnlyCancelOrCheckpointEvents() {
        val result = BrainStateReconciler().reconcile(listOf(
            BrainJournalEvent(1, "task_started", "task-c"),
            BrainJournalEvent(2, "task_cancelled", "task-c"),
            BrainJournalEvent(3, "checkpoint_written", "task-c")
        ))
        assertEquals(listOf("task-c"), result.unresolvedTasks)
        assertTrue(result.cancelledTasks.isEmpty())
        assertFalse(result.checkpointAvailable)
    }

    @Test fun PythonParityDoesNotTreatQueuedOrNeedsInputAsStartedTasks() {
        val result = BrainStateReconciler().reconcile(listOf(
            BrainJournalEvent(1, "task_queued", "task-q"),
            BrainJournalEvent(2, "task_needs_input", "task-q")
        ))
        assertTrue(result.unresolvedTasks.isEmpty())
    }

    @Test fun emptyJournalProducesEmptyState() {
        val result = BrainStateReconciler().reconcile(emptyList())
        assertEquals(0, result.memoryEvents)
        assertNull(result.latestEventKind)
        assertFalse(result.checkpointAvailable)
    }
}
