package id.dw.terminal

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import androidx.core.content.ContextCompat
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Instant
import java.util.concurrent.TimeUnit

/**
 * Bounded background inbox refresh. Notifications contain no message body;
 * the authenticated in-app history remains the only place message content is shown.
 */
internal class TerminalInboxSyncWorker(
    appContext: Context,
    parameters: WorkerParameters
) : CoroutineWorker(appContext, parameters) {
    override suspend fun doWork(): Result {
        val token = TokenVault.load(applicationContext)
            ?: return Result.success()
        if (token.toByteArray(Charsets.UTF_8).size < 32) return Result.success()

        val cursor = TerminalInboxCursor(applicationContext)
        val after = cursor.current()
        return try {
            val fresh = TerminalApi(DW_TERMINAL_ORIGIN, token).inbox(after)
            if (isStopped || fresh.isEmpty()) return Result.success()

            fresh.asSequence()
                .filter { it.direction == "dw_to_owner" && cursor.isNewSinceBaseline(it.createdAt) }
                .forEach { showReplyNotification(applicationContext, it.id) }

            if (!cursor.advance(fresh.maxOf { it.id })) {
                Result.retry()
            } else {
                Result.success()
            }
        } catch (error: TerminalHttpException) {
            if (error.statusCode in 400..499 && error.statusCode != 429) {
                Result.failure()
            } else {
                Result.retry()
            }
        } catch (_: Exception) {
            Result.retry()
        }
    }

    private fun showReplyNotification(context: Context, messageId: Long) {
        if (
            Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(
                context,
                Manifest.permission.POST_NOTIFICATIONS
            ) != PackageManager.PERMISSION_GRANTED
        ) return

        val manager = context.getSystemService(NotificationManager::class.java) ?: return
        manager.createNotificationChannel(
            NotificationChannel(
                CHANNEL_ID,
                "Balasan DW",
                NotificationManager.IMPORTANCE_DEFAULT
            )
        )
        val intent = Intent(context, MainActivity::class.java)
        val pendingIntent = PendingIntent.getActivity(
            context,
            (messageId % Int.MAX_VALUE).toInt(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )
        val notification = Notification.Builder(context, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_notify_chat)
            .setContentTitle("DW Terminal")
            .setContentText("DW mengirim balasan baru.")
            .setContentIntent(pendingIntent)
            .setOnlyAlertOnce(true)
            .setAutoCancel(true)
            .build()
        manager.notify((messageId % Int.MAX_VALUE).toInt(), notification)
    }

    companion object {
        private const val UNIQUE_WORK_NAME = "dw-terminal-inbox-sync"
        private const val CHANNEL_ID = "dw_terminal_replies"

        fun enqueue(context: Context) {
            val request = PeriodicWorkRequestBuilder<TerminalInboxSyncWorker>(
                15, TimeUnit.MINUTES
            )
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
                UNIQUE_WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                request
            )
        }

        fun cancel(context: Context) {
            WorkManager.getInstance(context.applicationContext).cancelUniqueWork(UNIQUE_WORK_NAME)
        }
    }
}

/** Monotonic, synchronous cursor so a process restart cannot replay old history. */
internal class TerminalInboxCursor(context: Context) {
    private val preferences = context.applicationContext.getSharedPreferences(
        "dw_terminal_inbox_sync_v1",
        Context.MODE_PRIVATE
    )

    fun current(): Long = synchronized(LOCK) {
        preferences.getLong(CURSOR_KEY, 0L).coerceAtLeast(0L)
    }

    fun initializeBaseline(lastSeenMessageId: Long, baselineMillis: Long): Boolean = synchronized(LOCK) {
        require(lastSeenMessageId >= 0L && baselineMillis >= 0L)
        if (preferences.getBoolean(INITIALIZED_KEY, false)) {
            val current = preferences.getLong(CURSOR_KEY, 0L).coerceAtLeast(0L)
            if (lastSeenMessageId <= current) return@synchronized true
            return@synchronized preferences.edit().putLong(CURSOR_KEY, lastSeenMessageId).commit()
        }
        preferences.edit()
            .putLong(CURSOR_KEY, lastSeenMessageId)
            .putLong(BASELINE_KEY, baselineMillis)
            .putBoolean(INITIALIZED_KEY, true)
            .commit()
    }

    fun isNewSinceBaseline(createdAt: String): Boolean = synchronized(LOCK) {
        val baseline = preferences.getLong(BASELINE_KEY, Long.MAX_VALUE)
        val createdAtMillis = runCatching {
            createdAt.toLongOrNull()?.let { Instant.ofEpochSecond(it).toEpochMilli() }
                ?: Instant.parse(createdAt).toEpochMilli()
        }.getOrNull() ?: return@synchronized false
        createdAtMillis >= baseline
    }

    fun advance(next: Long): Boolean = synchronized(LOCK) {
        require(next >= 0L)
        val current = preferences.getLong(CURSOR_KEY, 0L).coerceAtLeast(0L)
        if (next <= current) return@synchronized true
        preferences.edit().putLong(CURSOR_KEY, next).commit()
    }

    private companion object {
        val LOCK = Any()
        const val CURSOR_KEY = "last_seen_message_id"
        const val BASELINE_KEY = "baseline_timestamp_ms"
        const val INITIALIZED_KEY = "baseline_initialized"
    }
}
