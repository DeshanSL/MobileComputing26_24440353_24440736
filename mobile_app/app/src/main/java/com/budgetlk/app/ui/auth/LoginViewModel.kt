package com.budgetlk.app.ui.auth

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.budgetlk.app.auth.AuthManager
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import javax.inject.Inject

data class LoginUiState(
    val isLoading: Boolean = false,
    val error: String? = null,
)

@HiltViewModel
class LoginViewModel @Inject constructor(
    private val authManager: AuthManager,
) : ViewModel() {

    private val _state = MutableStateFlow(LoginUiState())
    val state = _state.asStateFlow()

    fun onSignInResult(idToken: String?, errorMessage: String? = null, onSuccess: () -> Unit = {}) {
        if (idToken == null) {
            _state.value = LoginUiState(error = errorMessage ?: "Sign-in failed. Please try again.")
            return
        }
        onSuccess()
    }

    fun clearError() {
        _state.value = _state.value.copy(error = null)
    }
}
