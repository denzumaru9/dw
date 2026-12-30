package id.dw.terminal.core.sandbox

import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class RestrictedAlgorithmSandboxTest {
    @Test
    fun candidatePassesReferenceCasesInsideSafeInterpreter() {
        val cases = JSONArray()
            .put(org.json.JSONObject().put("input", 2).put("expected", 4))
            .put(org.json.JSONObject().put("input", 9).put("expected", 18))
            .toString()

        val result = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { return input * 2; }",
            "solve",
            cases
        )

        assertEquals("PASS", org.json.JSONObject(result).getString("status"))
        assertEquals(2, org.json.JSONObject(result).getInt("passed"))
        assertTrue(result.contains("host_access"))
        assertTrue(result.contains("candidate_executed"))
    }

    @Test
    fun reportsWrongOutputInsteadOfCallingItVerified() {
        val cases = JSONArray()
            .put(org.json.JSONObject().put("input", 2).put("expected", 5))
            .toString()

        val result = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { return input + 1; }",
            "solve",
            cases
        )

        assertEquals("FAIL", org.json.JSONObject(result).getString("status"))
        assertEquals(0, org.json.JSONObject(result).getInt("passed"))
    }

    @Test
    fun instructionBudgetStopsInfiniteLoop() {
        val result = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { while (true) {} }",
            "solve",
            JSONArray().put(org.json.JSONObject().put("input", 0).put("expected", 0)).toString()
        )

        assertEquals("BLOCKED", org.json.JSONObject(result).getString("status"))
        assertEquals("instruction_budget_exceeded", org.json.JSONObject(result).getString("reason"))
    }

    @Test
    fun hostJavaPackagesAreNotAvailableToCandidate() {
        val result = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { return Packages.java.lang.System.getProperty('user.home'); }",
            "solve",
            JSONArray().put(org.json.JSONObject().put("input", 0).put("expected", "no-host")).toString()
        )

        assertFalse(result.contains("/data/user/"))
        assertTrue(org.json.JSONObject(result).getString("status") in setOf("ERROR", "FAIL"))
    }

    @Test
    fun arrayAndStringAllocationGuardsRejectExcessiveSingleOperations() {
        val largeArray = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { return new Array(100000000).length; }",
            "solve",
            JSONArray().put(org.json.JSONObject().put("input", 0).put("expected", 0)).toString()
        )
        assertEquals("ERROR", org.json.JSONObject(largeArray).getString("status"))
        assertTrue(largeArray.contains("Array length exceeds sandbox memory guard"))

        val largeString = RestrictedAlgorithmSandbox.verify(
            "function solve(input) { return 'x'.repeat(1000000000); }",
            "solve",
            JSONArray().put(org.json.JSONObject().put("input", 0).put("expected", "x")).toString()
        )
        assertEquals("ERROR", org.json.JSONObject(largeString).getString("status"))
        assertTrue(largeString.contains("String repeat exceeds sandbox memory guard"))
    }

    @Test
    fun rejectsOversizedAndMalformedTestCaseContractsBeforeEvaluation() {
        assertTrue(runCatching {
            RestrictedAlgorithmSandbox.verify(
                "function solve(input) { return input; }",
                "solve",
                "[]"
            )
        }.isFailure)
        assertTrue(runCatching {
            RestrictedAlgorithmSandbox.verify(
                "function solve(input) { return input; }",
                "solve",
                "x".repeat(RestrictedAlgorithmSandbox.MAX_CASES_JSON_CHARS + 1)
            )
        }.isFailure)
    }

    @Test
    fun compilerParsesWithoutExecutingTopLevelCandidateCode() {
        val compiled = org.json.JSONObject(RestrictedAlgorithmSandbox.compile(
            "throw new Error('must not execute'); function solve(input) { return input + 1; }"
        ))
        assertEquals("COMPILED", compiled.getString("status"))
        assertEquals(false, compiled.getBoolean("candidate_executed"))
        assertEquals("Rhino", compiled.getString("compiler"))
    }

    @Test
    fun compilerRejectsMalformedJavaScriptSyntax() {
        val rejected = org.json.JSONObject(RestrictedAlgorithmSandbox.compile(
            "function solve( { return 1; "
        ))
        assertEquals("SYNTAX_ERROR", rejected.getString("status"))
        assertEquals(false, rejected.getBoolean("candidate_executed"))
    }
}
