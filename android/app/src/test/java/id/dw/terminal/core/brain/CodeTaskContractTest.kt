package id.dw.terminal.core.brain

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CodeTaskContractTest {
    private val valid = """{
        "schema_version":1,
        "goal":"Add deterministic parser validation",
        "language":"kotlin",
        "target_paths":["src/Parser.kt"],
        "target_symbols":["Parser.parse"],
        "invariants":["Input must be bounded"],
        "constraints":["No network or filesystem writes"],
        "acceptance_cases":["Valid input parses","Malformed input is rejected"]
    }"""

    @Test
    fun parsesStructuredTaskAndResolvesSourceAnchors() {
        val task = CodeTaskContract.parse(valid)
        assertEquals("kotlin", task.language)
        assertEquals(listOf("Parser.parse"), task.targetSymbols)
        assertTrue(task.validateTargets(setOf("src/Parser.kt")).isEmpty())
        assertEquals(listOf("src/Parser.kt"), task.validateTargets(emptySet()))
    }

    @Test
    fun rejectsUnsupportedSchemaLanguageAndUnsafePaths() {
        assertFalse(runCatching { CodeTaskContract.parse(valid.replace("\"schema_version\":1", "\"schema_version\":2")) }.isSuccess)
        assertFalse(runCatching { CodeTaskContract.parse(valid.replace("\"language\":\"kotlin\"", "\"language\":\"brainfuck\"")) }.isSuccess)
        assertFalse(runCatching { CodeTaskContract.parse(valid.replace("src/Parser.kt", "../secrets/token.txt")) }.isSuccess)
    }

    @Test
    fun requiresAtLeastOneAcceptanceCaseAndBoundsTaskItems() {
        assertFalse(runCatching {
            CodeTaskContract.parse(valid.replace("\"acceptance_cases\":[\"Valid input parses\",\"Malformed input is rejected\"]", "\"acceptance_cases\":[]"))
        }.isSuccess)
        assertFalse(runCatching { CodeTaskContract.parse("x".repeat(16_001)) }.isSuccess)
    }
}
