package id.dw.terminal.core.sandbox

import org.json.JSONArray
import org.json.JSONObject
import org.mozilla.javascript.Context
import org.mozilla.javascript.ContextFactory
import org.mozilla.javascript.Scriptable

/**
 * Restricted JavaScript algorithm harness: no Java classes, filesystem, Android
 * context, shell, network, or DW app capabilities. Run only in isolated service.
 */
object RestrictedAlgorithmSandbox {
    const val MAX_SOURCE_CHARS = 12_000
    const val MAX_CASES = 20
    const val MAX_CASES_JSON_CHARS = 16_000
    const val MAX_INSTRUCTIONS = 150_000
    const val MAX_OUTPUT_CHARS = 8_000

    private class SandboxLimitException : RuntimeException("Algorithm instruction budget exceeded.")

    private class BoundedContextFactory : ContextFactory() {
        override fun makeContext(): Context {
            val context = super.makeContext()
            context.languageVersion = Context.VERSION_ES6
            context.optimizationLevel = -1
            context.instructionObserverThreshold = 1_000
            context.setClassShutter { false }
            context.putThreadLocal(INSTRUCTION_COUNTER, 0)
            return context
        }

        override fun observeInstructionCount(context: Context, instructionCount: Int) {
            val previous = (context.getThreadLocal(INSTRUCTION_COUNTER) as? Int) ?: 0
            val next = previous + instructionCount
            if (next > MAX_INSTRUCTIONS) throw SandboxLimitException()
            context.putThreadLocal(INSTRUCTION_COUNTER, next)
        }
    }

    fun verify(source: String, functionName: String, casesJson: String): String {
        require(source.isNotBlank() && source.length <= MAX_SOURCE_CHARS) {
            "Candidate source must contain 1..$MAX_SOURCE_CHARS characters."
        }
        require(functionName.matches(Regex("[A-Za-z_$][A-Za-z0-9_$]{0,63}"))) {
            "Candidate function name is invalid."
        }
        require(casesJson.length in 2..MAX_CASES_JSON_CHARS) { "Algorithm test cases exceed their bound." }
        val cases = JSONArray(casesJson)
        require(cases.length() in 1..MAX_CASES) { "Algorithm verification needs 1..$MAX_CASES test cases." }
        for (index in 0 until cases.length()) {
            val item = cases.optJSONObject(index) ?: throw IllegalArgumentException("Case $index must be a JSON object.")
            require(item.has("input") && item.has("expected")) { "Each case must include input and expected." }
        }

        val harness = """
            var __dwCases = JSON.parse(${JSONObject.quote(casesJson)});
            function __dwCanonical(value) {
                if (value === null || typeof value !== "object") return JSON.stringify(value);
                if (Array.isArray(value)) return "[" + value.map(__dwCanonical).join(",") + "]";
                return "{" + Object.keys(value).sort().map(function(key) {
                    return JSON.stringify(key) + ":" + __dwCanonical(value[key]);
                }).join(",") + "}";
            }
            if (typeof $functionName !== "function") throw new Error("Candidate function was not defined.");
            var __dwResults = [];
            var __dwPassed = 0;
            for (var __dwIndex = 0; __dwIndex < __dwCases.length; __dwIndex++) {
                var __dwActual = $functionName(__dwCases[__dwIndex].input);
                var __dwExpected = __dwCases[__dwIndex].expected;
                var __dwOk = __dwCanonical(__dwActual) === __dwCanonical(__dwExpected);
                if (__dwOk) __dwPassed++;
                __dwResults.push({index: __dwIndex, passed: __dwOk,
                    actual: __dwOk ? undefined : __dwActual});
            }
            JSON.stringify({status: __dwPassed === __dwCases.length ? "PASS" : "FAIL",
                total: __dwCases.length, passed: __dwPassed, mismatches: __dwResults.filter(function(item) {
                    return !item.passed;
                }).slice(0, 5)});
        """.trimIndent()

        return try {
            val output = BoundedContextFactory().call { context ->
                val scope: Scriptable = context.initSafeStandardObjects(null, false)
                context.evaluateString(scope, source, "owner-candidate.js", 1, null)
                context.evaluateString(scope, harness, "dw-sandbox-harness.js", 1, null)
            }
            val result = Context.toString(output)
            require(result.length <= MAX_OUTPUT_CHARS) { "Sandbox output exceeds its bound." }
            val parsed = JSONObject(result)
            parsed.put("instruction_budget", MAX_INSTRUCTIONS)
            parsed.put("isolation", "Android isolated UID + Rhino safe standard objects")
            parsed.put("host_access", "denied")
            parsed.put("candidate_executed", true)
            parsed.toString()
        } catch (error: SandboxLimitException) {
            JSONObject().put("status", "BLOCKED").put("reason", "instruction_budget_exceeded")
                .put("candidate_executed", false).toString()
        } catch (error: Exception) {
            JSONObject().put("status", "ERROR")
                .put("reason", (error.message ?: error.javaClass.simpleName).take(300))
                .put("candidate_executed", false).toString()
        }
    }

    private const val INSTRUCTION_COUNTER = "dw.algorithm.sandbox.instructions"
}
