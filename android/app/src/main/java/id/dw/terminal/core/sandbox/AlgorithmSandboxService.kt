package id.dw.terminal.core.sandbox

import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.Message
import android.os.Messenger
import org.json.JSONObject

/**
 * Compiles and tests candidate JavaScript away from the isolated process main looper.
 * The service has no app permissions and is declared with isolatedProcess=true.
 */
class AlgorithmSandboxService : Service() {
    private lateinit var workerThread: HandlerThread

    private val messenger: Messenger by lazy {
        Messenger(Handler(workerThread.looper) { message ->
            val reply = message.replyTo
            val request = message.data
            val source = request.getString(KEY_SOURCE).orEmpty()
            val function = request.getString(KEY_FUNCTION).orEmpty()
            val cases = request.getString(KEY_CASES).orEmpty()
            val result = try {
                when (message.what) {
                    MSG_COMPILE -> RestrictedAlgorithmSandbox.compile(source)
                    MSG_VERIFY -> RestrictedAlgorithmSandbox.verify(source, function, cases)
                    else -> JSONObject().put("status", "REJECTED")
                        .put("reason", "unknown_sandbox_operation")
                        .put("candidate_executed", false).toString()
                }
            } catch (error: Exception) {
                JSONObject()
                    .put("status", "REJECTED")
                    .put("reason", error.javaClass.simpleName.take(80))
                    .put("candidate_executed", false)
                    .toString()
            }
            runCatching {
                reply?.send(Message.obtain(null, MSG_RESULT).apply {
                    data = Bundle().apply { putString(KEY_RESULT, result) }
                })
            }
            true
        })
    }

    override fun onCreate() {
        super.onCreate()
        workerThread = HandlerThread("dw-algorithm-sandbox-worker").apply { start() }
    }

    override fun onBind(intent: Intent?): IBinder = messenger.binder

    override fun onDestroy() {
        if (::workerThread.isInitialized) workerThread.quitSafely()
        super.onDestroy()
        // This process is declared isolatedProcess=true and owns no application
        // permissions. Terminate it after the client unbinds so native operations
        // that outlive their budget cannot linger.
        android.os.Process.killProcess(android.os.Process.myPid())
    }

    companion object {
        const val MSG_COMPILE = 0
        const val MSG_VERIFY = 1
        const val MSG_RESULT = 2
        const val KEY_SOURCE = "source"
        const val KEY_FUNCTION = "function"
        const val KEY_CASES = "cases"
        const val KEY_RESULT = "result"
    }
}
