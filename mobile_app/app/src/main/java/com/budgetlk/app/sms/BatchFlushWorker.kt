package com.budgetlk.app.sms

import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.budgetlk.app.data.local.OutboxDao
import com.budgetlk.app.data.remote.ApiService
import com.budgetlk.app.data.remote.BatchItem
import com.budgetlk.app.data.remote.BatchPayload
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import retrofit2.HttpException
import java.security.MessageDigest

/** E2 variant A1: send everything in the outbox as one POST /sms/batch. Per-message results decide what is deleted. */
@HiltWorker
class BatchFlushWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted workerParams: WorkerParameters,
    private val apiService: ApiService,
    private val outbox: OutboxDao,
) : CoroutineWorker(context, workerParams) {

    override suspend fun doWork(): Result {
        val cfg = ExpConfig.get(applicationContext)
        val deviceId = sha256(
            Settings.Secure.getString(applicationContext.contentResolver, Settings.Secure.ANDROID_ID) ?: "unknown"
        )
        var round = 0
        while (true) {
            val rows = outbox.pending(100)
            if (rows.isEmpty()) return Result.success()
            round++
            val ids = rows.map { PipelineLog.id(it.sender, it.body, it.receivedAt) }
            PipelineLog.log(
                "batch_attempt", ids.first(), "run_attempt" to (runAttemptCount + 1), "round" to round, "size" to rows.size,
                "reason" to (inputData.getString(KEY_REASON) ?: "?"), "oldest_age_ms" to (System.currentTimeMillis() - rows.first().queuedAt),
            )
            val payload = BatchPayload(rows.map { BatchItem(it.sender, it.body, it.receivedAt) }, deviceId)
            val chars = rows.sumOf { it.sender.length + it.body.length + it.receivedAt.length }
            val t0 = SystemClock.elapsedRealtime()
            val response = try {
                apiService.submitSmsBatch(payload)
            } catch (e: HttpException) {
                PipelineLog.log("batch_http", ids.first(), "code" to e.code(), "ms" to (SystemClock.elapsedRealtime() - t0), "size" to rows.size)
                return failOrGiveUp(rows.map { it.id })
            } catch (e: Exception) {
                PipelineLog.log("batch_http", ids.first(), "code" to -1, "ms" to (SystemClock.elapsedRealtime() - t0), "size" to rows.size, "error" to e.javaClass.simpleName)
                return failOrGiveUp(rows.map { it.id })
            }
            val ms = SystemClock.elapsedRealtime() - t0
            PipelineLog.log("batch_http", ids.first(), "code" to 200, "ms" to ms, "size" to rows.size, "payload_chars" to chars)
            val done = mutableListOf<Long>()
            val retry = mutableListOf<Long>()
            for (r in response.results) {
                val row = rows.getOrNull(r.index) ?: continue
                PipelineLog.log("http", ids[r.index], "code" to r.code, "ms" to ms, "batched" to true)
                // Same rule as the single path: stored, duplicate and "not a transaction" are final; the rest is retried
                if (r.code == 200 || r.code == 201 || r.code == 422) done += row.id else retry += row.id
            }
            if (done.isNotEmpty()) outbox.delete(done)
            if (retry.isNotEmpty()) {
                outbox.incrementAttempts(retry)
                return failOrGiveUp(retry)
            }
            return finishRound(cfg)
        }
    }

    /** One batch per flush. Messages that arrived while it was in flight wait for the next window. */
    private suspend fun finishRound(cfg: ExpConfig.Values): Result {
        if (outbox.count() > 0) {
            androidx.work.WorkManager.getInstance(applicationContext).enqueueUniqueWork(
                BatchScheduler.FLUSH_WINDOW, androidx.work.ExistingWorkPolicy.APPEND_OR_REPLACE,
                BatchScheduler.request(cfg, delayS = cfg.windowS, reason = "leftover"),
            )
        }
        return Result.success()
    }

    private suspend fun failOrGiveUp(ids: List<Long>): Result {
        outbox.incrementAttempts(ids)
        return if (runAttemptCount < 3) Result.retry() else Result.failure()
    }

    private fun sha256(input: String): String =
        MessageDigest.getInstance("SHA-256").digest(input.toByteArray()).joinToString("") { "%02x".format(it) }

    companion object {
        const val KEY_REASON = "reason"
    }
}
