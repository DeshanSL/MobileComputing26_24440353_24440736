package com.budgetlk.app.sms

import android.content.Context
import android.provider.Settings
import androidx.hilt.work.HiltWorker
import androidx.work.CoroutineWorker
import androidx.work.WorkerParameters
import com.budgetlk.app.data.local.SmsQueueDao
import com.budgetlk.app.data.local.SmsQueueEntity
import com.budgetlk.app.data.remote.ApiService
import com.budgetlk.app.data.remote.SmsPayload
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import retrofit2.HttpException
import java.security.MessageDigest
import java.time.Instant
import java.time.format.DateTimeParseException

@HiltWorker
class SmsForwardWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted workerParams: WorkerParameters,
    private val apiService: ApiService,
    private val smsQueueDao: SmsQueueDao,
) : CoroutineWorker(context, workerParams) {

    override suspend fun doWork(): Result {
        val sender = inputData.getString(KEY_SENDER) ?: return Result.failure()
        val body = inputData.getString(KEY_BODY) ?: return Result.failure()
        val receivedAt = inputData.getString(KEY_RECEIVED_AT) ?: return Result.failure()

        // Drop messages older than 7 days — no point forwarding stale data
        try {
            val receivedInstant = Instant.parse(receivedAt)
            if (Instant.now().epochSecond - receivedInstant.epochSecond > 7 * 24 * 3600) {
                return Result.success()
            }
        } catch (_: DateTimeParseException) { /* proceed anyway */ }

        val deviceId = sha256(
            Settings.Secure.getString(applicationContext.contentResolver, Settings.Secure.ANDROID_ID)
                ?: "unknown"
        )

        return try {
            apiService.submitSms(SmsPayload(sender, body, receivedAt, deviceId))
            Result.success()
        } catch (e: HttpException) {
            when (e.code()) {
                401 -> saveToQueue(sender, body, receivedAt) // auth failure — don't retry
                422 -> Result.success() // not a transaction — not an error
                else -> if (runAttemptCount < 3) Result.retry() else saveToQueue(sender, body, receivedAt)
            }
        } catch (e: Exception) {
            if (runAttemptCount < 3) Result.retry() else saveToQueue(sender, body, receivedAt)
        }
    }

    private suspend fun saveToQueue(sender: String, body: String, receivedAt: String): Result {
        smsQueueDao.enqueue(SmsQueueEntity(sender = sender, body = body, receivedAt = receivedAt))
        return Result.failure()
    }

    private fun sha256(input: String): String {
        val bytes = MessageDigest.getInstance("SHA-256").digest(input.toByteArray())
        return bytes.joinToString("") { "%02x".format(it) }
    }

    companion object {
        const val KEY_SENDER = "sender"
        const val KEY_BODY = "body"
        const val KEY_RECEIVED_AT = "received_at"
    }
}
