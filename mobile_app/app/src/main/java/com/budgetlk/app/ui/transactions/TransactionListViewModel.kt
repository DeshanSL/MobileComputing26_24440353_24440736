package com.budgetlk.app.ui.transactions

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import android.os.SystemClock
import com.budgetlk.app.data.TransactionRepository
import com.budgetlk.app.sms.PipelineLog
import com.budgetlk.app.data.remote.Transaction
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import javax.inject.Inject

data class TransactionFilters(
    val bank: String? = null,
    val spendingType: String? = null,
    val category: String? = null,
    val from: LocalDate = LocalDate.now().withDayOfMonth(1),
    val to: LocalDate = LocalDate.now(),
)

data class TransactionListUiState(
    val isLoading: Boolean = false,
    val transactions: List<Transaction> = emptyList(),
    val hasMore: Boolean = false,
    val nextCursor: String? = null,
    val filters: TransactionFilters = TransactionFilters(),
    val error: String? = null,
)

@HiltViewModel
class TransactionListViewModel @Inject constructor(
    private val repository: TransactionRepository,
) : ViewModel() {

    private val _state = MutableStateFlow(TransactionListUiState())
    val state = _state.asStateFlow()

    private val fmt = DateTimeFormatter.ISO_LOCAL_DATE

    init {
        load(reset = true)
        backgroundSync()
    }

    /** E7: show the cached list at once, then bring the cache up to date and reload only if something changed. */
    private fun backgroundSync() {
        viewModelScope.launch {
            val outcome = repository.sync()
            if (outcome is TransactionRepository.SyncOutcome.Done && outcome.changed) load(reset = true)
        }
    }

    fun applyFilters(filters: TransactionFilters) {
        _state.value = _state.value.copy(filters = filters)
        load(reset = true)
    }

    fun loadNextPage() {
        if (!_state.value.hasMore || _state.value.isLoading) return
        load(reset = false)
    }

    fun refresh() = if (repository.cacheActive()) backgroundSync() else load(reset = true)

    private fun load(reset: Boolean) {
        val filters = _state.value.filters
        val cursor = if (reset) null else _state.value.nextCursor

        viewModelScope.launch {
            val t0 = SystemClock.elapsedRealtime()
            _state.value = _state.value.copy(isLoading = true, error = null)
            repository.getTransactions(
                from = filters.from.format(fmt),
                to = filters.to.format(fmt),
                bank = filters.bank,
                type = filters.spendingType,
                category = filters.category,
                limit = 50,
                cursor = cursor,
            ).onSuccess { response ->
                PipelineLog.log("list_loaded", "-", "ms" to (SystemClock.elapsedRealtime() - t0), "rows" to response.data.size, "source" to repository.lastSource)
                _state.value = _state.value.copy(
                    isLoading = false,
                    transactions = if (reset) response.data else _state.value.transactions + response.data,
                    hasMore = response.has_more,
                    nextCursor = response.next_cursor,
                )
            }.onFailure { e ->
                _state.value = _state.value.copy(isLoading = false, error = e.message)
            }
        }
    }
}
