package com.budgetlk.app.sms

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.ExistingWorkPolicy
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import com.budgetlk.app.data.local.OutboxDao
import com.budgetlk.app.data.local.OutboxEntity
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.android.EntryPointAccessors
import dagger.hilt.components.SingletonComponent
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import java.util.concurrent.TimeUnit

@EntryPoint
@InstallIn(SingletonComponent::class)
interface OutboxEntryPoint {
    fun outboxDao(): OutboxDao
}

/** E2 variant A1: store the SMS in the outbox and make sure a flush is scheduled for the end of the current window. */
object BatchScheduler {
    const val FLUSH_WINDOW = "batch_flush_window"
    private const val FLUSH_NOW = "batch_flush_now"

    fun add(context: Context, cfg: ExpConfig.Values, sender: String, body: String, receivedAt: String, id: String) {
        val dao = EntryPointAccessors.fromApplication(context.applicationContext, OutboxEntryPoint::class.java).outboxDao()
        // A few milliseconds on the receiver thread; acceptable for the experiment build.
        val pending = runBlocking(Dispatchers.IO) {
            dao.insert(OutboxEntity(sender = sender, body = body, receivedAt = receivedAt))
            dao.count()
        }
        PipelineLog.log("outboxed", id, "pending" to pending)
        val wm = WorkManager.getInstance(context)
        if (pending >= cfg.maxBatch) {
            wm.enqueueUniqueWork(FLUSH_NOW, ExistingWorkPolicy.KEEP, request(cfg, delayS = 0, reason = "size"))
        } else {
            // KEEP: the timer starts with the first message of a window and is not pushed back by later ones
            wm.enqueueUniqueWork(FLUSH_WINDOW, ExistingWorkPolicy.KEEP, request(cfg, delayS = cfg.windowS, reason = "window"))
        }
    }

    fun request(cfg: ExpConfig.Values, delayS: Long, reason: String) =
        OneTimeWorkRequestBuilder<BatchFlushWorker>()
            .setInitialDelay(delayS, TimeUnit.SECONDS)
            .setConstraints(
                Constraints.Builder()
                    .setRequiredNetworkType(if (cfg.requireUnmetered) NetworkType.UNMETERED else NetworkType.CONNECTED)
                    .setRequiresBatteryNotLow(cfg.batteryNotLow)
                    .build()
            )
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .setInputData(androidx.work.workDataOf(BatchFlushWorker.KEY_REASON to reason))
            .build()
}
