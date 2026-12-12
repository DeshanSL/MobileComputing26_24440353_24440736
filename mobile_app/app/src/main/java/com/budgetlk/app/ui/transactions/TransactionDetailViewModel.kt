package com.budgetlk.app.ui.transactions

import androidx.lifecycle.SavedStateHandle
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.budgetlk.app.data.TransactionRepository
import com.budgetlk.app.data.remote.Transaction
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

data class DetailUiState(
    val isLoading: Boolean = false,
    val transaction: Transaction? = null,
    val error: String? = null,
    val isSaving: Boolean = false,
)

@HiltViewModel
class TransactionDetailViewModel @Inject constructor(
    savedStateHandle: SavedStateHandle,
    private val repository: TransactionRepository,
) : ViewModel() {

    private val transactionId: String = checkNotNull(savedStateHandle["id"])

    private val _state = MutableStateFlow(DetailUiState())
    val state = _state.asStateFlow()

    private val _events = MutableSharedFlow<DetailEvent>()
    val events = _events.asSharedFlow()

    init {
        // Transaction data comes from the list — re-fetch via transactions endpoint would need a
        // GET /transactions/:id endpoint (not in current server spec). For now, load from list.
        // This ViewModel holds state passed from the list screen via saved state or navigation arg.
        // The actual Transaction object is fetched in the list and the detail navigates with just the ID.
        // Since the server doesn't have a single-item GET, we'll show a loading placeholder.
        _state.value = DetailUiState(isLoading = false)
    }

    fun setTransaction(transaction: Transaction) {
        _state.value = DetailUiState(transaction = transaction)
    }

    fun updateCategory(category: String) {
        val tx = _state.value.transaction ?: return
        viewModelScope.launch {
            _state.value = _state.value.copy(isSaving = true)
            repository.updateCategory(tx.id, category)
                .onSuccess {
                    _state.value = _state.value.copy(
                        isSaving = false,
                        transaction = tx.copy(category = category, category_overridden = true),
                    )
                }
                .onFailure { e ->
                    _state.value = _state.value.copy(isSaving = false, error = e.message)
                }
        }
    }

    fun delete(onDeleted: () -> Unit) {
        val tx = _state.value.transaction ?: return
        viewModelScope.launch {
            repository.deleteTransaction(tx.id)
                .onSuccess { onDeleted() }
                .onFailure { e ->
                    _state.value = _state.value.copy(error = e.message)
                }
        }
    }
}

sealed class DetailEvent {
    object Deleted : DetailEvent()
}
