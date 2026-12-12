package com.budgetlk.app.widget

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.doublePreferencesKey
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.longPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.actionStartActivity
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetManager
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.state.updateAppWidgetState
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.currentState
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.layout.width
import androidx.glance.state.PreferencesGlanceStateDefinition
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import com.budgetlk.app.MainActivity
import java.util.concurrent.TimeUnit

class BudgetWidget : GlanceAppWidget() {

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        provideContent { Content() }
    }

    @Composable
    private fun Content() {
        val prefs = currentState<Preferences>()
        val spending = prefs[SPENDING_KEY] ?: 0.0
        val period = prefs[PERIOD_KEY] ?: "—"
        val failedCount = prefs[FAILED_COUNT_KEY] ?: 0
        val updatedAt = prefs[UPDATED_AT_KEY] ?: 0L
        val pendingReturnable = prefs[RETURNABLE_KEY] ?: 0.0

        // Outer container — dark slate background
        Box(
            modifier = GlanceModifier
                .fillMaxSize()
                .background(ColorProvider(Color(0xFF0F172A)))
                .clickable(actionStartActivity<MainActivity>()),
        ) {
            Column(modifier = GlanceModifier.fillMaxSize()) {

                // ── Header bar (indigo) ──────────────────────────────────
                Box(
                    modifier = GlanceModifier
                        .fillMaxWidth()
                        .background(ColorProvider(Color(0xFF4F46E5)))
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                ) {
                    Row(
                        modifier = GlanceModifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "SpendTracked",
                            style = TextStyle(
                                color = ColorProvider(Color.White),
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                            ),
                            modifier = GlanceModifier.defaultWeight(),
                        )
                        Text(
                            text = period,
                            style = TextStyle(
                                color = ColorProvider(Color(0xCCFFFFFF)),
                                fontSize = 11.sp,
                            ),
                        )
                    }
                }

                // ── Amount section ───────────────────────────────────────
                Column(
                    modifier = GlanceModifier
                        .fillMaxWidth()
                        .defaultWeight()
                        .padding(horizontal = 14.dp, vertical = 10.dp),
                ) {
                    Text(
                        text = "LKR %,.0f".format(spending),
                        style = TextStyle(
                            color = ColorProvider(Color.White),
                            fontSize = 24.sp,
                            fontWeight = FontWeight.Bold,
                        ),
                    )
                    Spacer(GlanceModifier.height(2.dp))
                    Text(
                        text = "Total Spending",
                        style = TextStyle(
                            color = ColorProvider(Color(0xFF94A3B8)),
                            fontSize = 11.sp,
                        ),
                    )

                    // Returnable indicator (if any pending)
                    if (pendingReturnable > 0.0) {
                        Spacer(GlanceModifier.height(6.dp))
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                text = "↩",
                                style = TextStyle(
                                    color = ColorProvider(Color(0xFF10B981)),
                                    fontSize = 11.sp,
                                ),
                            )
                            Spacer(GlanceModifier.width(4.dp))
                            Text(
                                text = "LKR %,.0f returnable pending".format(pendingReturnable),
                                style = TextStyle(
                                    color = ColorProvider(Color(0xFF10B981)),
                                    fontSize = 11.sp,
                                ),
                            )
                        }
                    }
                }

                // ── Footer bar ───────────────────────────────────────────
                Box(
                    modifier = GlanceModifier
                        .fillMaxWidth()
                        .background(ColorProvider(Color(0xFF1E293B)))
                        .padding(horizontal = 14.dp, vertical = 6.dp),
                ) {
                    Row(
                        modifier = GlanceModifier.fillMaxWidth(),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        if (failedCount > 0) {
                            Text(
                                text = "⚠ $failedCount failed",
                                style = TextStyle(
                                    color = ColorProvider(Color(0xFFFFCC80)),
                                    fontSize = 10.sp,
                                ),
                                modifier = GlanceModifier.defaultWeight(),
                            )
                        } else {
                            Spacer(GlanceModifier.defaultWeight())
                        }
                        Text(
                            text = if (updatedAt == 0L) "Not synced" else timeAgo(updatedAt),
                            style = TextStyle(
                                color = ColorProvider(Color(0xFF64748B)),
                                fontSize = 10.sp,
                            ),
                        )
                    }
                }
            }
        }
    }

    private fun timeAgo(millis: Long): String {
        val diff = System.currentTimeMillis() - millis
        return when {
            diff < TimeUnit.MINUTES.toMillis(1) -> "Just now"
            diff < TimeUnit.HOURS.toMillis(1) -> "${TimeUnit.MILLISECONDS.toMinutes(diff)}m ago"
            diff < TimeUnit.DAYS.toMillis(1) -> "${TimeUnit.MILLISECONDS.toHours(diff)}h ago"
            else -> "${TimeUnit.MILLISECONDS.toDays(diff)}d ago"
        }
    }

    companion object {
        val SPENDING_KEY = doublePreferencesKey("widget_total_spending")
        val PERIOD_KEY = stringPreferencesKey("widget_period")
        val FAILED_COUNT_KEY = intPreferencesKey("widget_failed_count")
        val UPDATED_AT_KEY = longPreferencesKey("widget_updated_at")
        val RETURNABLE_KEY = doublePreferencesKey("widget_pending_returnable")

        suspend fun updateData(
            context: Context,
            spending: Double,
            period: String,
            failedCount: Int,
            pendingReturnable: Double = 0.0,
        ) {
            val ids = GlanceAppWidgetManager(context).getGlanceIds(BudgetWidget::class.java)
            if (ids.isEmpty()) return
            for (id in ids) {
                updateAppWidgetState(context, PreferencesGlanceStateDefinition, id) { prefs ->
                    prefs.toMutablePreferences().also {
                        it[SPENDING_KEY] = spending
                        it[PERIOD_KEY] = period
                        it[FAILED_COUNT_KEY] = failedCount
                        it[UPDATED_AT_KEY] = System.currentTimeMillis()
                        it[RETURNABLE_KEY] = pendingReturnable
                    }
                }
            }
            BudgetWidget().updateAll(context)
        }
    }
}
