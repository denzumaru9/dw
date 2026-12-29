package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class NativeCodingEngineTest {
    private val engine = NativeCodingEngine()

    @Test
    fun composesInventoryDiagnosticsAndSelfImprovementPlan() {
        val input = "/code-engine improve greeting quality\n" +
            "=== FILE: src/Main.kt ===\n" +
            "fun greeting(name: String) = \"Hello, \$name\"\n"

        val report = engine.run(input)

        assertEquals("analyze_plan", report.mode)
        assertEquals(1, report.sourceFiles)
        assertTrue(report.sourceDigests.containsKey("src/Main.kt"))
        assertTrue(report.output.contains("CODING EXECUTION GRAPH"))
        assertTrue(report.output.contains("SELF-IMPROVEMENT BACKLOG"))
        assertTrue(report.output.contains("NOT_RUN: no candidate proposal supplied"))
        assertTrue(report.output.contains("does not crawl the device"))
    }

    @Test
    fun validatesAnchoredProposalAndKeepsItProposalOnly() {
        val input = "/code-engine update greeting\n" +
            "=== FILE: Main.kt ===\n" +
            "fun greeting() = \"hello\"\n" +
            "=== PROPOSAL ===\n" +
            """{"status":"proposal_ready","summary":"Update greeting text safely","edits":[{"path":"Main.kt","old":"hello","new":"hello DW"}]}"""

        val report = engine.run(input)

        assertEquals("analyze_plan_validate_proposal", report.mode)
        assertTrue(report.output.contains("PROPOSAL_READY"))
        assertTrue(report.output.contains("No repository file was modified"))
    }

    @Test
    fun executesStructuredCodingContractAgainstExplicitSourceInventory() {
        val task = """{"schema_version":1,"goal":"Improve parser validation","language":"kotlin","target_paths":["src/Parser.kt"],"target_symbols":["Parser.parse"],"invariants":["Input is bounded"],"constraints":["No file writes"],"acceptance_cases":["Valid source passes","Invalid source fails"]}"""
        val input = "/code-engine structured task\n=== TASK ===\n" + task +
            "\n=== FILE: src/Parser.kt ===\nfun parse(input: String) = input.trim()\n"
        val report = engine.run(input)
        assertTrue(report.output.contains("Structured task: schema=1 language=kotlin"))
        assertTrue(report.output.contains("Invariant: Input is bounded"))
        assertTrue(report.output.contains("Acceptance case: Invalid source fails"))
        assertTrue(!report.output.contains("UNRESOLVED TARGET PATHS"))
    }

    @Test
    fun proposalRejectsProtectedPathsAndPathsOutsideStructuredTargetSet() {
        val protectedPath = "android/app/src/main/java/id/dw/terminal/core/policy/CapabilityPolicy.kt"
        val source = "=== FILE: $protectedPath ===\\nfun policy() = \\"safe\\""
        val proposal = """{"status":"proposal_ready","summary":"Change policy","edits":[{"path":"$protectedPath","old":"safe","new":"unsafe"}]}"""
        val protectedResult = BrainEngineeringEngine().validatePatchProposal(proposal, source, setOf(protectedPath))
        assertTrue(protectedResult.startsWith("PROPOSAL_REJECTED"))
        assertTrue(protectedResult.contains("protected path"))

        val ordinarySource = "=== FILE: src/Main.kt ===\\nfun main() = \\"safe\\""
        val ordinaryProposal = """{"status":"proposal_ready","summary":"Change main","edits":[{"path":"src/Main.kt","old":"safe","new":"hello"}]}"""
        val outOfScope = BrainEngineeringEngine().validatePatchProposal(ordinaryProposal, ordinarySource, setOf("src/Other.kt"))
        assertTrue(outOfScope.startsWith("PROPOSAL_REJECTED"))
        assertTrue(outOfScope.contains("declared target set"))
    }

    @Test
    fun structuredTaskWithMissingTargetBlocksProposalValidation() {
        val task = """{"schema_version":1,"goal":"Change parser","language":"kotlin","target_paths":["src/Parser.kt"],"target_symbols":["Parser.parse"],"invariants":["Input bounded"],"constraints":["No writes"],"acceptance_cases":["Valid input passes"]}"""
        val input = "/code-engine structured task\\n=== TASK ===\\n" + task +
            "\\n=== FILE: src/Main.kt ===\\nfun main() = \\"hello\\"\\n" +
            "=== PROPOSAL ===\\n" +
            """{"status":"proposal_ready","summary":"Change main","edits":[{"path":"src/Main.kt","old":"hello","new":"hello DW"}]}"""
        val report = engine.run(input)
        assertTrue(report.output.contains("PROPOSAL_BLOCKED: declared target paths are absent"))
        assertTrue(!report.output.contains("PROPOSAL_READY"))
    }
    @Test(expected = IllegalArgumentException::class)
    fun rejectsRequestWithoutExplicitSourceBundle() {
        engine.run("/code-engine fix my repository")
    }
}
