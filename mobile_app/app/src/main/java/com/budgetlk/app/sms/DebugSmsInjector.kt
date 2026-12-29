package com.budgetlk.app.sms

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.util.Base64
import com.budgetlk.app.data.TransactionRepository
import dagger.hilt.EntryPoint
import dagger.hilt.InstallIn
import dagger.hilt.android.EntryPointAccessors
import dagger.hilt.components.SingletonComponent
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/**
 * Experiment-only entry point: feeds an SMS into the same path a real one takes (filter, WorkManager job, /sms).
 * It is declared in the debug and profile manifests only, so release builds never register it.
 *
 *   adb shell am broadcast -n com.budgetlk.app.exp/com.budgetlk.app.sms.DebugSmsInjector \
 *       -a com.budgetlk.app.INJECT_SMS --es sender COMBANK --es body_b64 <base64 of the body> [--es received_at <ISO-8601 with offset>]
 *
 * The body is base64 so quotes and newlines survive the adb shell. received_at defaults to now.
 */
class DebugSmsInjector : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (!PipelineLog.enabled) return
        when (intent.action) {
            ACTION_SET_CONFIG -> { ExpConfig.set(context, intent.extras ?: return); return }
            ACTION_START_TRACE -> {
                intent.extras?.let { ExpConfig.set(context, it) } // variant etc. may be passed along
                TracePlayer.start(
                    context,
                    delayS = intent.getStringExtra("delay_s")?.toLongOrNull() ?: 60,
                    repeats = intent.getStringExtra("repeats")?.toIntOrNull() ?: 1,
                    gapS = intent.getStringExtra("gap_s")?.toLongOrNull() ?: 360,
                )
                return
            }
            ACTION_E7_PROBE -> { e7Probe(context, intent); return }
            ACTION -> Unit
            else -> return
        }
        val sender = intent.getStringExtra("sender") ?: return
        val body = intent.getStringExtra("body_b64")?.let { String(Base64.decode(it, Base64.DEFAULT), Charsets.UTF_8) }
            ?: intent.getStringExtra("body") ?: return
        val receivedAt = intent.getStringExtra("received_at")
            ?: OffsetDateTime.now().format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)
        SmsReceiver.handle(context, sender, body, receivedAt, source = "inject")
    }

    /**
     * E7: times the repository calls the screens use, without driving the UI.
     *   adb shell am broadcast -n <pkg>/<this class> -a com.budgetlk.app.E7_PROBE --es what list|summary|sync|state|edit|delete [--es id <txn id>] [--es category <name>]
     * Result lines (tag BLK_PIPE): probe_list / probe_summary / probe_sync / probe_state / probe_edit / probe_delete.
     */
    private fun e7Probe(context: Context, intent: Intent) {
        val what = intent.getStringExtra("what") ?: return
        val id = intent.getStringExtra("id"); val category = intent.getStringExtra("category") ?: "Dining"
        val repo = EntryPointAccessors.fromApplication(context.applicationContext, RepoEntryPoint::class.java).transactionRepository()
        val pending = goAsync()
        CoroutineScope(Dispatchers.IO).launch {
            try {
                val t0 = SystemClock.elapsedRealtime()
                fun ms() = SystemClock.elapsedRealtime() - t0
                when (what) {
                    "list" -> repo.getTransactions(from = "2000-01-01", to = "2100-01-01", limit = 50).fold(
                        { PipelineLog.log("probe_list", "-", "ms" to ms(), "rows" to it.data.size, "source" to repo.lastSource, "ok" to true, "first_id" to it.data.firstOrNull()?.id?.take(12)) },
                        { PipelineLog.log("probe_list", "-", "ms" to ms(), "ok" to false, "error" to it.javaClass.simpleName) })
                    "summary" -> repo.getSummary().fold(
                        { PipelineLog.log("probe_summary", "-", "ms" to ms(), "total" to it.total_spending, "source" to repo.lastSource, "ok" to true) },
                        { PipelineLog.log("probe_summary", "-", "ms" to ms(), "ok" to false, "error" to it.javaClass.simpleName) })
                    "sync" -> { val o = repo.sync(); PipelineLog.log("probe_sync", "-", "ms" to ms(), "outcome" to o.javaClass.simpleName, "changed" to ((o as? TransactionRepository.SyncOutcome.Done)?.changed)) }
                    "state" -> { val r = repo.getTransactions(from = "2000-01-01", to = "2100-01-01", limit = 200); PipelineLog.log("probe_state", "-", "cached_first_page" to (r.getOrNull()?.data?.size), "pending" to repo.pendingCount(), "cache_active" to repo.cacheActive()) }
                    "edit" -> id?.let { val r = repo.updateCategory(it, category); PipelineLog.log("probe_edit", "-", "ms" to ms(), "ok" to r.isSuccess, "pending" to repo.pendingCount()) }
                    "delete" -> id?.let { val r = repo.deleteTransaction(it); PipelineLog.log("probe_delete", "-", "ms" to ms(), "ok" to r.isSuccess, "pending" to repo.pendingCount()) }
                }
            } finally { pending.finish() }
        }
    }

    companion object {
        const val ACTION_E7_PROBE = "com.budgetlk.app.E7_PROBE"
        const val ACTION = "com.budgetlk.app.INJECT_SMS"
        const val ACTION_SET_CONFIG = "com.budgetlk.app.SET_CONFIG"
        const val ACTION_START_TRACE = "com.budgetlk.app.START_TRACE"
    }
}

@EntryPoint
@InstallIn(SingletonComponent::class)
interface RepoEntryPoint {
    fun transactionRepository(): TransactionRepository
}
