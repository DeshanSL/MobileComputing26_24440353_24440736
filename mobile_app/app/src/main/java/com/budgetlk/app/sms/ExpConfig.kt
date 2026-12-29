package com.budgetlk.app.sms

import android.content.Context

/**
 * Experiment settings for the E2 batching study, kept in SharedPreferences and set over adb (DebugSmsInjector SET_CONFIG).
 * In release builds PipelineLog.enabled is false, so the variant is always A0 (the original one-job-per-SMS behaviour).
 *   A0 = one WorkManager job and one POST /sms per SMS (original)
 *   A1 = outbox plus one flush per window (or when max_batch messages are waiting), sent with POST /sms/batch
 * require_unmetered / battery_not_low add WorkManager constraints to A1 flushes (only meaningful off Wi-Fi / on low battery).
 */
object ExpConfig {
    private const val PREFS = "exp_config"

    data class Values(
        val variant: String,
        val windowS: Long,
        val maxBatch: Int,
        val maxAgeS: Long,
        val requireUnmetered: Boolean,
        val batteryNotLow: Boolean,
        val cache: Boolean,
    )

    fun get(context: Context): Values {
        if (!PipelineLog.enabled) return Values("A0", 0, 1, 0, false, false, true)
        val p = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return Values(
            variant = p.getString("variant", "A0") ?: "A0",
            windowS = p.getLong("window_s", 300),
            maxBatch = p.getInt("max_batch", 20),
            maxAgeS = p.getLong("max_age_s", 600),
            requireUnmetered = p.getBoolean("require_unmetered", false),
            batteryNotLow = p.getBoolean("battery_not_low", false),
            cache = p.getBoolean("cache", true),
        )
    }

    fun set(context: Context, extras: android.os.Bundle) {
        val e = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE).edit()
        extras.getString("variant")?.let { e.putString("variant", it) }
        extras.getString("window_s")?.toLongOrNull()?.let { e.putLong("window_s", it) }
        extras.getString("max_batch")?.toIntOrNull()?.let { e.putInt("max_batch", it) }
        extras.getString("max_age_s")?.toLongOrNull()?.let { e.putLong("max_age_s", it) }
        extras.getString("require_unmetered")?.let { e.putBoolean("require_unmetered", it == "true") }
        extras.getString("battery_not_low")?.let { e.putBoolean("battery_not_low", it == "true") }
        extras.getString("cache")?.let { e.putBoolean("cache", it == "true") } // E7: false = original network-only behaviour (experiment builds only)
        e.apply()
    }
}
