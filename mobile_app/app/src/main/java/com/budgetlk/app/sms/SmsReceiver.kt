package com.budgetlk.app.sms

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.provider.Telephony
import androidx.work.BackoffPolicy
import androidx.work.Constraints
import androidx.work.NetworkType
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.workDataOf
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.concurrent.TimeUnit

class SmsReceiver : BroadcastReceiver() {

    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Telephony.Sms.Intents.SMS_RECEIVED_ACTION) return

        val messages = Telephony.Sms.Intents.getMessagesFromIntent(intent) ?: return

        // Group multi-part messages by originating address
        val grouped = messages.groupBy { it.originatingAddress ?: "" }

        for ((sender, parts) in grouped) {
            val body = parts.joinToString("") { it.messageBody ?: "" }
            val receivedAt = Instant.ofEpochMilli(parts.first().timestampMillis)
                .atZone(ZoneId.systemDefault())
                .format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)

            handle(context, sender, body, receivedAt, source = "sms")
        }
    }

    companion object {
        /** Filter, then enqueue. Shared by the real receiver and the experiment-only injector. */
        fun handle(context: Context, sender: String, body: String, receivedAt: String, source: String) {
            val id = PipelineLog.id(sender, body, receivedAt)
            PipelineLog.log("received", id, "source" to source, "body_chars" to body.length)
            val forward = SmsFilter.shouldForward(sender, body)
            PipelineLog.log("filter", id, "forward" to forward)
            if (!forward) return
            val cfg = ExpConfig.get(context)
            if (cfg.variant == "A1") {
                BatchScheduler.add(context, cfg, sender, body, receivedAt, id)
            } else {
                enqueueForward(context, sender, body, receivedAt, id)
            }
        }

        private fun enqueueForward(context: Context, sender: String, body: String, receivedAt: String, id: String) {
            val constraints = Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build()

            val request = OneTimeWorkRequestBuilder<SmsForwardWorker>()
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .setInputData(
                    workDataOf(
                        SmsForwardWorker.KEY_SENDER to sender,
                        SmsForwardWorker.KEY_BODY to body,
                        SmsForwardWorker.KEY_RECEIVED_AT to receivedAt,
                        SmsForwardWorker.KEY_ENQUEUED_WALL to System.currentTimeMillis(),
                    )
                )
                .build()

            WorkManager.getInstance(context).enqueue(request)
            PipelineLog.log("enqueued", id)
        }
    }
}
