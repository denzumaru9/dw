package id.dw.terminal

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.util.concurrent.TimeUnit

internal class OutboxFlushWorker(
    appContext: Context,
    parameters: WorkerParameters
) : CoroutineWorker(appContext, parameters) {
    override suspend fun doWork(): Result {
        val token = TokenVault.load(applicationContext)
            ?: return Result.failure()
        val pending = try {
            TerminalOutbox(applicationContext).pending()
        } catch (_: Exception) {
            // Keystore/ciphertext errors need owner attention, not blind retries.
            return Result.failure()
        }
        if (pending.isEmpty()) return Result.success()

        val outbox = TerminalOutbox(applicationContext)
        for (item in pending) {
            try {
                TerminalApi(DW_TERMINAL_ORIGIN, token).send(item.text, item.id)
                outbox.remove(item.id)
            } catch (error: TerminalHttpException) {
                // Permanent authorization/client errors need owner action; retry only
                // rate limits and transient server responses.
                if (error.statusCode in 400..499 && error.statusCode != 429) {
                    return Result.failure()
                }
                return Result.retry()
            } catch (_: Exception) {
                // Stable message IDs make WorkManager retries idempotent.
                return Result.retry()
            }
        }
        return Result.success()
    }

    companion object {
        private const val UNIQUE_WORK_NAME = "dw-terminal-outbox-flush"

        fun cancel(context: Context) {
            WorkManager.getInstance(context.applicationContext).cancelUniqueWork(UNIQUE_WORK_NAME)
        }

        fun enqueue(context: Context) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build()
            val request = OneTimeWorkRequestBuilder<OutboxFlushWorker>()
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build()
            WorkManager.getInstance(context.applicationContext).enqueueUniqueWork(
                UNIQUE_WORK_NAME,
                ExistingWorkPolicy.APPEND_OR_REPLACE,
                request
            )
        }
    }
}
