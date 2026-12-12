package com.budgetlk.app.data

import android.content.Context
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import com.budgetlk.app.data.local.SmsQueueDao
import com.budgetlk.app.data.local.SmsQueueEntity
import com.budgetlk.app.sms.SmsForwardWorker
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.Flow
import java.util.concurrent.TimeUnit
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class PendingSmsRepository @Inject constructor(
    private val dao: SmsQueueDao,
    @ApplicationContext private val context: Context,
) {
    val failedSms: Flow<List<SmsQueueEntity>> = dao.getAllFlow()

    suspend fun retryAll() {
        val pending = dao.getAll()
        for (sms in pending) {
            dao.delete(sms.id)
            enqueue(sms)
        }
    }

    private fun enqueue(sms: SmsQueueEntity) {
        val request = OneTimeWorkRequestBuilder<SmsForwardWorker>()
            .setConstraints(Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build())
            .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
            .setInputData(
                workDataOf(
                    SmsForwardWorker.KEY_SENDER to sms.sender,
                    SmsForwardWorker.KEY_BODY to sms.body,
                    SmsForwardWorker.KEY_RECEIVED_AT to sms.receivedAt,
                )
            )
            .build()
        WorkManager.getInstance(context).enqueue(request)
    }
}
