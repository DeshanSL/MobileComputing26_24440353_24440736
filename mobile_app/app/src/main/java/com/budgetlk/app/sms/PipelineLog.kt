package com.budgetlk.app.sms

import android.content.Context
import android.os.SystemClock
import android.util.Log
import com.budgetlk.app.BuildConfig
import java.io.File
import java.security.MessageDigest

/**
 * One log line per pipeline step of an SMS, for experiments. Active only in experiment builds
 * (debug/profile, where EXP_STATIC_TOKEN is set); release builds log nothing.
 *
 * Format: BLK_PIPE ev=<event> id=<12 hex> wall=<epoch ms> mono=<elapsed ms> [key=value ...]
 * The id is the first 12 hex chars of SHA-256(sender + body + received_at), the same value the
 * backend logs as `sms`, so phone and server records of one SMS can be joined.
 */
object PipelineLog {
    const val TAG = "BLK_PIPE"
    val enabled: Boolean = BuildConfig.EXP_STATIC_TOKEN.isNotEmpty()

    // Experiment builds also append every line to a file, because logcat's 5 MiB ring buffer wraps within ~35 min on this phone.
    // Pull it with: adb pull /sdcard/Android/data/<package>/files/blk_pipe.log
    @Volatile private var file: File? = null

    fun init(context: Context) {
        if (!enabled) return
        file = File(context.getExternalFilesDir(null), "blk_pipe.log")
    }

    fun id(sender: String, body: String, receivedAt: String): String =
        MessageDigest.getInstance("SHA-256")
            .digest((sender + body + receivedAt).toByteArray())
            .joinToString("") { "%02x".format(it) }
            .take(12)

    fun log(event: String, id: String, vararg extra: Pair<String, Any?>) {
        if (!enabled) return
        val tail = extra.joinToString(" ") { "${it.first}=${it.second}" }
        val line = "ev=$event id=$id wall=${System.currentTimeMillis()} mono=${SystemClock.elapsedRealtime()} $tail".trimEnd()
        Log.i(TAG, line)
        try { file?.let { synchronized(this) { it.appendText("$line\n") } } } catch (_: Exception) { }
    }
}
