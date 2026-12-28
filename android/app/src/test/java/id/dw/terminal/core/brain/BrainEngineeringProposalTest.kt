package id.dw.terminal.core.brain

import org.junit.Assert.assertTrue
import org.junit.Test

class BrainEngineeringProposalTest {
    private val engine = BrainEngineeringEngine()

    @Test
    fun validatesUniqueSourceAnchorsAndReturnsSourceAndCandidateDigests() {
        val source = "=== FILE: Main.kt ===\nfun greeting() = \"hello\""
        val proposal = """{"status":"proposal_ready","summary":"Update greeting text","edits":[{"path":"Main.kt","old":"hello","new":"hello DW"}]}"""

        val result = engine.validatePatchProposal(proposal, source)

        assertTrue(result, result.contains("PROPOSAL_READY"))
        assertTrue(result.contains("Edits verified: 1"))
        assertTrue(result.contains("SHA-256 source Main.kt:"))
        assertTrue(result.contains("SHA-256 candidate Main.kt:"))
        assertTrue(result.contains("No repository file was modified"))
    }

    @Test
    fun rejectsAmbiguousAnchorsWithoutApplyingAnyChange() {
        val source = "=== FILE: Main.kt ===\nval greeting = \"hello\"\nval other = \"hello\""
        val proposal = """{"status":"proposal_ready","summary":"Change greeting","edits":[{"path":"Main.kt","old":"hello","new":"hello DW"}]}"""

        val result = engine.validatePatchProposal(proposal, source)

        assertTrue(result.startsWith("PROPOSAL_REJECTED"))
        assertTrue(result, result.contains("anchor must occur exactly once"))
        assertTrue(result.contains("No file was modified"))
    }
}
