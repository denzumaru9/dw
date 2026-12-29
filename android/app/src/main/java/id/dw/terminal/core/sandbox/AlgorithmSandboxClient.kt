package id.dw.terminal.core.sandbox

import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.ServiceConnection
import android.os.Bundle
import android.os.Handler
import android.os.HandlerThread
import android.os.Message
import android.os.Messenger
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicReference

/** Synchronous bounded IPC client; callers must invoke it off the main/UI thread. */
class AlgorithmSandboxClient(private val context: Context) {
    fun compile(source: String): String {
        require(source.isNotBlank() && source.length <= RestrictedAlgorithmSandbox.MAX_SOURCE_CHARS)
        return invoke(AlgorithmSandboxService.MSG_COMPILE, source, "", "")
    }

    fun verify(source: String, functionName: String, casesJson: String): String {
        require(source.length <= RestrictedAlgorithmSandbox.MAX_SOURCE_CHARS)
        require(casesJson.length <= RestrictedAlgorithmSandbox.MAX_CASES_JSON_CHARS)
        return invoke(AlgorithmSandboxService.MSG_VERIFY, source, functionName, casesJson)
    }

    private fun invoke(messageCode: Int, source: String, functionName: String, casesJson: String): String {
        val latch = CountDownLatch(1)
        val response = AtomicReference<String?>()
        val worker = HandlerThread("dw-algorithm-sandbox-ipc").apply { start() }
        val replyMessenger = Messenger(Handler(worker.looper) { message ->
            response.set(message.data.getString(AlgorithmSandboxService.KEY_RESULT))
            latch.countDown()
            true
        })
        var bound = false
        val remote = AtomicReference<Messenger?>()
        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName, binder: android.os.IBinder) {
                remote.set(Messenger(binder))
                try {
                    remote.get()?.send(Message.obtain(null, messageCode).apply {
                        data = Bundle().apply {
                            putString(AlgorithmSandboxService.KEY_SOURCE, source)
                            putString(AlgorithmSandboxService.KEY_FUNCTION, functionName)
                            putString(AlgorithmSandboxService.KEY_CASES, casesJson)
                        }
                        replyTo = replyMessenger
                    }) ?: run {
                        response.set(blocked("isolated_service_unavailable"))
                        latch.countDown()
                    }
                } catch (_: Exception) {
                    response.set(blocked("ipc_send_failed"))
                    latch.countDown()
                }
            }

            override fun onServiceDisconnected(name: ComponentName) {
                response.compareAndSet(null, blocked("isolated_process_disconnected"))
                latch.countDown()
            }

            override fun onBindingDied(name: ComponentName) {
                response.compareAndSet(null, blocked("isolated_process_binding_died"))
                latch.countDown()
            }

            override fun onNullBinding(name: ComponentName) {
                response.compareAndSet(null, blocked("isolated_process_null_binding"))
                latch.countDown()
            }
        }

        try {
            bound = context.bindService(
                Intent(context, AlgorithmSandboxService::class.java),
                connection,
                Context.BIND_AUTO_CREATE
            )
            if (!bound) return blocked("isolated_service_unavailable")
            if (!latch.await(MAX_WALL_TIME_SECONDS, TimeUnit.SECONDS)) {
                return blocked("wall_time_budget_exceeded")
            }
            return response.get() ?: blocked("isolated_service_empty_result")
        } catch (_: InterruptedException) {
            Thread.currentThread().interrupt()
            return blocked("caller_interrupted")
        } catch (error: Exception) {
            return blocked("ipc_error_${error.javaClass.simpleName}")
        } finally {
            if (bound) runCatching { context.unbindService(connection) }
            worker.quitSafely()
        }
    }

    private fun blocked(reason: String) = JSONObject()
        .put("status", "BLOCKED")
        .put("reason", reason)
        .put("candidate_executed", false)
        .put("isolation", "Android isolated UID")
        .toString()

    companion object { const val MAX_WALL_TIME_SECONDS = 4L }
}
