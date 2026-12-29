package id.dw.terminal

import android.app.Service
import android.content.Intent
import android.os.Binder
import android.os.IBinder
import androidx.compose.runtime.mutableStateOf
import id.dw.terminal.core.DwCoreRuntime

/**
 * Bound, process-local host for DW Core.
 *
 * Runtime creation is deferred until a previously verified Owner session exists.
 * This avoids permanently poisoning the service when Android binds it before the
 * first interactive login has completed.
 */
class DwCoreService : Service() {
    inner class LocalBinder : Binder() {
        fun service(): DwCoreService = this@DwCoreService
    }

    private val binder = LocalBinder()
    private val runtimeState = mutableStateOf<DwCoreRuntime?>(null)

    /** Compose observes this property so a successful lazy initialization enables Terminal. */
    val runtime: DwCoreRuntime?
        get() = runtimeState.value

    var initializationError: String? = null
        private set

    @Synchronized
    fun initializeIfAuthenticated(): DwCoreRuntime? {
        runtimeState.value?.let { return it }
        if (!OfflineOwnerSession(applicationContext).isAuthenticated()) {
            initializationError = "owner_session_unavailable"
            return null
        }

        return try {
            DwCoreRuntime(applicationContext).also {
                runtimeState.value = it
                initializationError = null
            }
        } catch (error: Exception) {
            initializationError = error.javaClass.simpleName
            null
        }
    }

    @Synchronized
    fun closeRuntime() {
        runtimeState.value?.close()
        runtimeState.value = null
        initializationError = "runtime_closed"
    }

    override fun onCreate() {
        super.onCreate()
        // Do not create Core here: bindService() may happen before Owner login.
        initializationError = "waiting_for_owner_authentication"
    }

    override fun onBind(intent: Intent?): IBinder = binder

    override fun onDestroy() {
        closeRuntime()
        super.onDestroy()
    }
}
