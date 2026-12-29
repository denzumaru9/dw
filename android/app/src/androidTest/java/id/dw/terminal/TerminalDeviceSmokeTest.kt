package id.dw.terminal

import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.net.HttpURLConnection
import java.net.URL

@RunWith(AndroidJUnit4::class)
class TerminalDeviceSmokeTest {
    @Test
    fun activityStartsAndDeviceCapabilitiesAreReadableWithoutOwnerSession() {
        ActivityScenario.launch(MainActivity::class.java).use { scenario ->
            scenario.onActivity { activity ->
                assertFalse(activity.isFinishing)
                val capabilities = DeviceCapabilities.capture(activity)
                assertTrue(capabilities.androidApi >= 26)
                assertTrue(capabilities.cpuCoreCount >= 1)
                assertTrue(capabilities.appHeapClassMb >= 1)
                assertTrue(capabilities.toDisplayText().isNotBlank())
            }
        }
    }

    /** Read-only production smoke: proves Android's HTTPS stack reaches the deployed gateway. */
    @Test
    fun androidHttpsStackReachesWorkerHealthAndReadinessWithoutOwnerCredentials() {
        listOf(
            "/v1/health" to "ok",
            "/v1/ready" to "ready"
        ).forEach { (path, expectedStatus) ->
            val connection = URL(DW_TERMINAL_ORIGIN + path).openConnection() as HttpURLConnection
            try {
                connection.requestMethod = "GET"
                connection.connectTimeout = 10_000
                connection.readTimeout = 10_000
                connection.setRequestProperty("Accept", "application/json")
                assertEquals("Worker returned unexpected HTTP status for $path", 200, connection.responseCode)
                val payload = connection.inputStream.bufferedReader(Charsets.UTF_8).use { it.readText() }
                val json = JSONObject(payload)
                assertEquals(expectedStatus, json.getString("status"))
                assertEquals("dw-memory-worker", json.getString("service"))
            } finally {
                connection.disconnect()
            }
        }
    }
}
