package com.budgetlk.app.widget

import android.content.Context
import androidx.hilt.work.HiltWorker
import androidx.work.Constraints
import androidx.work.CoroutineWorker
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.NetworkType
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import com.budgetlk.app.data.PendingSmsRepository
import com.budgetlk.app.data.ReturnableRepository
import com.budgetlk.app.data.TransactionRepository
import dagger.assisted.Assisted
import dagger.assisted.AssistedInject
import kotlinx.coroutines.flow.first
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import java.util.concurrent.TimeUnit

@HiltWorker
class WidgetRefreshWorker @AssistedInject constructor(
    @Assisted context: Context,
    @Assisted params: WorkerParameters,
    private val repository: TransactionRepository,
    private val pendingSmsRepository: PendingSmsRepository,
    private val returnableRepository: ReturnableRepository,
) : CoroutineWorker(context, params) {

    override suspend fun doWork(): Result {
        val fmt = DateTimeFormatter.ISO_LOCAL_DATE
        val today = LocalDate.now()
        val from = today.withDayOfMonth(1).format(fmt)
        val to = today.format(fmt)

        repository.sync() // E7: refresh the local copy first (no-op when the cache is off or the server has no change feed)
        return repository.getSummary(from = from, to = to).fold(
            onSuccess = { summary ->
                val failedCount = pendingSmsRepository.failedSms.first().size
                val pendingReturnable = returnableRepository.getPendingTotal()
                BudgetWidget.updateData(
                    applicationContext,
                    spending = summary.total_spending,
                    period = "${summary.period.from} – ${summary.period.to}",
                    failedCount = failedCount,
                    pendingReturnable = pendingReturnable,
                )
                Result.success()
            },
            onFailure = { Result.retry() },
        )
    }

    companion object {
        private const val WORK_NAME = "budget_widget_refresh"

        fun schedule(context: Context) {
            val request = PeriodicWorkRequestBuilder<WidgetRefreshWorker>(1, TimeUnit.HOURS)
                .setConstraints(
                    Constraints.Builder()
                        .setRequiredNetworkType(NetworkType.CONNECTED)
                        .build()
                )
                .build()
            WorkManager.getInstance(context).enqueueUniquePeriodicWork(
                WORK_NAME,
                ExistingPeriodicWorkPolicy.KEEP,
                request,
            )
        }

        fun cancel(context: Context) {
            WorkManager.getInstance(context).cancelUniqueWork(WORK_NAME)
        }
    }
}
