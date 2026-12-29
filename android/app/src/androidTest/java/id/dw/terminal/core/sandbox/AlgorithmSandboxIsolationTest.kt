package id.dw.terminal.core.sandbox

import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONArray
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

@RunWith(AndroidJUnit4::class)
class AlgorithmSandboxIsolationTest {
    @Test
    fun isolatedServiceCompilesWithoutExecutingCandidateCode() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val result = JSONObject(AlgorithmSandboxClient(context).compile(
            "throw new Error('must not execute'); function solve(input) { return input + 1; }"
        ))
        assertEquals("COMPILED", result.getString("status"))
        assertEquals(false, result.getBoolean("candidate_executed"))
        assertEquals("Rhino", result.getString("compiler"))
    }

    @Test
    fun isolatedServiceExecutesBoundedCandidateAndReturnsEvidence() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val result = AlgorithmSandboxClient(context).verify(
            "function solve(input) { return input + 1; }",
            "solve",
            JSONArray().put(JSONObject().put("input", 1).put("expected", 2)).toString()
        )
        val parsed = JSONObject(result)
        assertEquals("PASS", parsed.getString("status"))
        assertEquals("Android isolated UID + Rhino safe standard objects", parsed.getString("isolation"))
        assertEquals("denied", parsed.getString("host_access"))
    }

    @Test
    fun isolatedServiceFailsClosedOnInstructionExhaustion() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val result = JSONObject(AlgorithmSandboxClient(context).verify(
            "function solve(input) { while (true) {} }",
            "solve",
            JSONArray().put(JSONObject().put("input", 0).put("expected", 0)).toString()
        ))
        assertEquals("BLOCKED", result.getString("status"))
        assertTrue(result.getString("reason") in setOf("instruction_budget_exceeded", "wall_time_budget_exceeded"))
    }
}
