package com.budgetlk.app.ui.dashboard

import android.content.Context
import android.os.SystemClock
import com.budgetlk.app.sms.PipelineLog
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.budgetlk.app.data.PendingSmsRepository
import com.budgetlk.app.data.ReturnableRepository
import com.budgetlk.app.data.TransactionRepository
import com.budgetlk.app.data.local.ReturnableItemEntity
import com.budgetlk.app.data.remote.SummaryResponse
import com.budgetlk.app.widget.BudgetWidget
import dagger.hilt.android.lifecycle.HiltViewModel
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.launchIn
import kotlinx.coroutines.flow.onEach
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import javax.inject.Inject

enum class Period(val label: String) {
    THIS_WEEK("This Week"),
    THIS_MONTH("This Month"),
    LAST_MONTH("Last Month"),
}

data class DashboardUiState(
    val isLoading: Boolean = false,
    val summary: SummaryResponse? = null,
    val selectedPeriod: Period = Period.THIS_MONTH,
    val error: String? = null,
    val failedSmsCount: Int = 0,
    val isRetrying: Boolean = false,
    val returnableItems: List<ReturnableItemEntity> = emptyList(),
    val showAddReturnableDialog: Boolean = false,
    val returnableToReturn: ReturnableItemEntity? = null,
)

@HiltViewModel
class DashboardViewModel @Inject constructor(
    @ApplicationContext private val context: Context,
    private val repository: TransactionRepository,
    private val pendingSmsRepository: PendingSmsRepository,
    private val returnableRepository: ReturnableRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(DashboardUiState())
    val state = _state.asStateFlow()

    private val fmt = DateTimeFormatter.ISO_LOCAL_DATE

    init {
        load()

        pendingSmsRepository.failedSms
            .onEach { list ->
                _state.value = _state.value.copy(failedSmsCount = list.size)
                refreshWidget()
            }
            .launchIn(viewModelScope)

        returnableRepository.activeItems
            .onEach { items ->
                _state.value = _state.value.copy(returnableItems = items)
                refreshWidget()
            }
            .launchIn(viewModelScope)
    }

    fun selectPeriod(period: Period) {
        _state.value = _state.value.copy(selectedPeriod = period)
        load()
    }

    fun refresh() = load()

    fun retryFailedSms() {
        viewModelScope.launch {
            _state.value = _state.value.copy(isRetrying = true)
            pendingSmsRepository.retryAll()
            _state.value = _state.value.copy(isRetrying = false)
        }
    }

    // ── Returnable dialogs ──────────────────────────────────────────────

    fun showAddReturnableDialog() {
        _state.value = _state.value.copy(showAddReturnableDialog = true)
    }

    fun dismissAddReturnableDialog() {
        _state.value = _state.value.copy(showAddReturnableDialog = false)
    }

    fun showReturnDialog(item: ReturnableItemEntity) {
        _state.value = _state.value.copy(returnableToReturn = item)
    }

    fun dismissReturnDialog() {
        _state.value = _state.value.copy(returnableToReturn = null)
    }

    // ── Returnable actions ──────────────────────────────────────────────

    fun addReturnable(description: String, totalAmount: Double, expectedReturn: Double) {
        viewModelScope.launch {
            returnableRepository.add(description, totalAmount, expectedReturn)
        }
    }

    fun logReturn(item: ReturnableItemEntity, amount: Double) {
        viewModelScope.launch {
            returnableRepository.logReturn(item.id, amount)
            // Auto-settle once the expected return amount has been fully received
            val newReturned = item.returnedAmount + amount
            if (newReturned >= item.expectedReturn) {
                returnableRepository.settle(item.id)
            }
        }
    }

    fun settleReturnable(id: Long) {
        viewModelScope.launch {
            returnableRepository.settle(id)
        }
    }

    // ── Internal ────────────────────────────────────────────────────────

    private fun load() {
        val (from, to) = _state.value.selectedPeriod.dateRange()
        viewModelScope.launch {
            val t0 = SystemClock.elapsedRealtime()
            _state.value = _state.value.copy(isLoading = true, error = null)
            repository.getSummary(from = from.format(fmt), to = to.format(fmt))
                .onSuccess { summary ->
                    PipelineLog.log("summary_loaded", "-", "ms" to (SystemClock.elapsedRealtime() - t0), "source" to repository.lastSource)
                    _state.value = _state.value.copy(isLoading = false, summary = summary)
                    refreshWidget()
                }
                .onFailure { e ->
                    _state.value = _state.value.copy(isLoading = false, error = e.message)
                }
            // E7: the summary above came from the local copy; bring it up to date and redraw only if something changed
            val outcome = repository.sync()
            if (outcome is TransactionRepository.SyncOutcome.Done && outcome.changed) {
                repository.getSummary(from = from.format(fmt), to = to.format(fmt)).onSuccess { summary ->
                    _state.value = _state.value.copy(summary = summary)
                    refreshWidget()
                }
            }
        }
    }

    private fun refreshWidget() {
        val summary = _state.value.summary ?: return
        viewModelScope.launch {
            val pendingReturnable = returnableRepository.getPendingTotal()
            BudgetWidget.updateData(
                context,
                spending = summary.total_spending,
                period = "${summary.period.from} – ${summary.period.to}",
                failedCount = _state.value.failedSmsCount,
                pendingReturnable = pendingReturnable,
            )
        }
    }

    private fun Period.dateRange(): Pair<LocalDate, LocalDate> {
        val today = LocalDate.now()
        return when (this) {
            Period.THIS_WEEK -> today.minusDays(today.dayOfWeek.value.toLong() - 1) to today
            Period.THIS_MONTH -> today.withDayOfMonth(1) to today
            Period.LAST_MONTH -> {
                val first = today.minusMonths(1).withDayOfMonth(1)
                first to first.plusMonths(1).minusDays(1)
            }
        }
    }
}
