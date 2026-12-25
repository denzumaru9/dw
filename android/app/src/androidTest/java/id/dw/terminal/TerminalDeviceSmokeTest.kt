package id.dw.terminal

import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith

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
}
