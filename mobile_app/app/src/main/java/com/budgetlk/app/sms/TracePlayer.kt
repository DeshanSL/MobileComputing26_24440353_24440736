package com.budgetlk.app.sms

import android.app.AlarmManager
import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import org.json.JSONObject
import java.time.OffsetDateTime
import java.time.format.DateTimeFormatter

/**
 * Experiment-only: replays a bundled trace of SMS (assets/trace.jsonl) on a timer, so a measurement run needs no cable.
 * Each message is injected from an exact alarm, like a real SMS arrival waking the device. Repeats are separated by a gap.
 * Start with: adb shell am broadcast -n <pkg>/com.budgetlk.app.sms.DebugSmsInjector -a com.budgetlk.app.START_TRACE
 *             --es delay_s 120 --es repeats 3 --es gap_s 360 [--es variant A1 --es window_s 300 ...]
 */
object TracePlayer {
    private const val PREFS = "trace_player"
    private const val ACTION_NEXT = "com.budgetlk.app.TRACE_NEXT"

    private class Msg(val offsetMs: Long, val sender: String, val body: String)

    private fun load(context: Context): List<Msg> =
        context.assets.open("trace.jsonl").bufferedReader().useLines { lines ->
            lines.filter { it.isNotBlank() }.map {
                val o = JSONObject(it)
                Msg((o.getDouble("offset_s") * 1000).toLong(), o.getString("sender"), o.getString("body"))
            }.toList()
        }

    fun start(context: Context, delayS: Long, repeats: Int, gapS: Long) {
        val msgs = try { load(context) } catch (e: Exception) { PipelineLog.log("trace_error", "-", "error" to e.message); return }
        val cfg = ExpConfig.get(context)
        val startMs = System.currentTimeMillis() + delayS * 1000
        val durationMs = msgs.last().offsetMs
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
            .putLong("start_ms", startMs).putInt("repeats", repeats).putLong("gap_ms", gapS * 1000)
            .putLong("duration_ms", durationMs).putInt("n", msgs.size).putInt("k", 0).apply()
        PipelineLog.log(
            "trace_armed", "-", "variant" to cfg.variant, "window_s" to cfg.windowS, "max_batch" to cfg.maxBatch,
            "n" to msgs.size, "repeats" to repeats, "gap_s" to gapS, "start_wall" to startMs, "duration_s" to durationMs / 1000,
        )
        schedule(context, startMs + msgs.first().offsetMs)
    }

    fun onAlarm(context: Context) {
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        val n = p.getInt("n", 0); if (n == 0) return
        val repeats = p.getInt("repeats", 1)
        var k = p.getInt("k", 0)
        if (k >= n * repeats) return
        val msgs = try { load(context) } catch (e: Exception) { return }
        val rep = k / n; val idx = k % n
        val startMs = p.getLong("start_ms", 0)
        val period = p.getLong("duration_ms", 0) + p.getLong("gap_ms", 0)
        val planned = startMs + rep * period + msgs[idx].offsetMs
        val now = System.currentTimeMillis()
        if (idx == 0) PipelineLog.log("trace_rep_start", "-", "rep" to (rep + 1))
        val receivedAt = OffsetDateTime.now().format(DateTimeFormatter.ISO_OFFSET_DATE_TIME)
        PipelineLog.log("trace_inject", "-", "rep" to (rep + 1), "idx" to idx, "late_ms" to (now - planned))
        SmsReceiver.handle(context, msgs[idx].sender, msgs[idx].body, receivedAt, source = "trace")
        k++
        p.edit().putInt("k", k).apply()
        if (k >= n * repeats) {
            PipelineLog.log("trace_done", "-", "total" to k)
            return
        }
        val nextRep = k / n; val nextIdx = k % n
        schedule(context, startMs + nextRep * period + msgs[nextIdx].offsetMs)
    }

    private fun schedule(context: Context, whenMs: Long) {
        val am = context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val pi = PendingIntent.getBroadcast(
            context, 0, Intent(context, TraceAlarmReceiver::class.java).setAction(ACTION_NEXT),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        // setAlarmClock is not throttled by Doze (like a real SMS arrival, which always wakes the device) and needs no extra permission.
        val show = PendingIntent.getActivity(
            context, 1, context.packageManager.getLaunchIntentForPackage(context.packageName),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        am.setAlarmClock(AlarmManager.AlarmClockInfo(whenMs, show), pi)
    }
}

class TraceAlarmReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (!PipelineLog.enabled) return
        TracePlayer.onAlarm(context)
    }
}
