package id.dw.terminal.core.engineering

import android.content.Context
import id.dw.terminal.core.sandbox.AlgorithmSandboxClient
import id.dw.terminal.core.sandbox.RestrictedAlgorithmSandbox
import org.json.JSONArray
import org.json.JSONObject

/**
 * Concrete JavaScript-only validators backed by the Android isolated-UID Rhino service.
 * Unsupported languages fail closed; this is not a Kotlin/Java/Python compiler.
 */
class IsolatedJavaScriptCompilerValidator(
    private val sandbox: AlgorithmSandboxClient
) : PatchValidator {
    override val id: String = "compiler"

    override fun validate(relativePath: String, language: String, candidateSource: String): PatchValidationResult {
        if (!supports(relativePath, language)) {
            return PatchValidationResult(id, false, "unsupported_compiler_language")
        }
        val result = runCatching { JSONObject(sandbox.compile(candidateSource)) }.getOrNull()
            ?: return PatchValidationResult(id, false, "isolated_compiler_unavailable")
        val passed = result.optString("status") == "COMPILED" &&
            result.optBoolean("candidate_executed", true).not()
        return PatchValidationResult(id, passed,
            if (passed) "rhino_es6_compile_pass_candidate_not_executed"
            else "compile_failed:${result.optString("status", "unknown")}")
    }

    companion object {
        internal fun supports(path: String, language: String): Boolean =
            language == "javascript" && path.substringAfterLast('.', "").lowercase() in setOf("js", "mjs")
    }
}

/** Runs Owner-supplied, bounded acceptance cases in the same isolated runtime. */
class IsolatedJavaScriptAcceptanceValidator(
    private val sandbox: AlgorithmSandboxClient,
    private val functionName: String,
    private val casesJson: String
) : PatchValidator {
    override val id: String = "tests"

    init {
        require(functionName.matches(Regex("[A-Za-z_$][A-Za-z0-9_$]{0,63}")))
        require(casesJson.length in 2..RestrictedAlgorithmSandbox.MAX_CASES_JSON_CHARS)
        require(JSONArray(casesJson).length() in 1..RestrictedAlgorithmSandbox.MAX_CASES)
    }

    override fun validate(relativePath: String, language: String, candidateSource: String): PatchValidationResult {
        if (!IsolatedJavaScriptCompilerValidator.supports(relativePath, language)) {
            return PatchValidationResult(id, false, "unsupported_test_language")
        }
        val result = runCatching {
            JSONObject(sandbox.verify(candidateSource, functionName, casesJson))
        }.getOrNull() ?: return PatchValidationResult(id, false, "isolated_test_runner_unavailable")
        val passed = result.optString("status") == "PASS" &&
            result.optBoolean("candidate_executed", false) &&
            result.optString("host_access") == "denied"
        return PatchValidationResult(id, passed,
            if (passed) "isolated_acceptance_tests_passed:${result.optInt("passed")}/${result.optInt("total")}"
            else "acceptance_tests_failed:${result.optString("status", "unknown")}")
    }
}

/** Creates the two mandatory real adapters; arbitrary process/shell validators are not accepted. */
object PhoneFirstPatchValidatorFactory {
    fun javascript(
        context: Context,
        functionName: String,
        acceptanceCasesJson: String
    ): List<PatchValidator> {
        val sandbox = AlgorithmSandboxClient(context.applicationContext)
        val tests = IsolatedJavaScriptAcceptanceValidator(sandbox, functionName, acceptanceCasesJson)
        return listOf(IsolatedJavaScriptCompilerValidator(sandbox), tests)
    }
}
