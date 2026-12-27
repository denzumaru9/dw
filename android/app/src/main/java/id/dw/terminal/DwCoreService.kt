package id.dw.terminal

import android.app.Service
import android.content.Intent
import android.os.Binder
import android.os.IBinder
import id.dw.terminal.core.DwCoreRuntime

/** Bound, process-local lifecycle host for the offline Core; it has no network worker or exported entry point. */
class DwCoreService : Service() {
    inner class LocalBinder : Binder() {
        fun service(): DwCoreService = this@DwCoreService
    }

    private val binder = LocalBinder()
    var runtime: DwCoreRuntime? = null
        private set
    var initializationError: String? = null
        private set

    override fun onCreate() {
        super.onCreate()
        try {
            runtime = DwCoreRuntime(applicationContext)
        } catch (error: Exception) {
            initializationError = error::class.java.simpleName
        }
    }

    override fun onBind(intent: Intent?): IBinder = binder

    override fun onDestroy() {
        runtime?.close()
        runtime = null
        super.onDestroy()
    }
}
