package id.dw.terminal.core.sandbox

import android.app.Service
import android.content.Intent
import android.os.Bundle
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.Message
import android.os.Messenger
import org.json.JSONObject

/** Runs only under Android's isolated service UID; IPC is bounded JSON messages. */
class AlgorithmSandboxService : Service() {
    private val messenger by lazy {
        Messenger(Handler(Looper.getMainLooper()) { message ->
            val reply = message.replyTo
            val request = message.data
            val source = request.getString(KEY_SOURCE).orEmpty()
            val function = request.getString(KEY_FUNCTION).orEmpty()
            val cases = request.getString(KEY_CASES).orEmpty()
            val result = try {
                RestrictedAlgorithmSandbox.verify(source, function, cases)
            } catch (error: Exception) {
                JSONObject().put("status", "REJECTED")
                    .put("reason", (error.message ?: error.javaClass.simpleName).take(300))
                    .put("candidate_executed", false).toString()
            }
            runCatching {
                reply.send(Message.obtain(null, MSG_RESULT).apply {
                    data = Bundle().apply { putString(KEY_RESULT, result) }
                })
            }
            true
        })
    }

    override fun onBind(intent: Intent?): IBinder = messenger.binder

    companion object {
        const val MSG_VERIFY = 1
        const val MSG_RESULT = 2
        const val KEY_SOURCE = "source"
        const val KEY_FUNCTION = "function"
        const val KEY_CASES = "cases"
        const val KEY_RESULT = "result"
    }
}
