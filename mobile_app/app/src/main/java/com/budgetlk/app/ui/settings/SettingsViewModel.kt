package com.budgetlk.app.ui.settings

import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.budgetlk.app.auth.AuthManager
import com.budgetlk.app.data.SettingsRepository
import com.budgetlk.app.data.TransactionRepository
import dagger.hilt.android.lifecycle.HiltViewModel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import javax.inject.Inject

data class SettingsUiState(
    val serverUrl: String = "",
    val wifiOnly: Boolean = false,
    val showNotifications: Boolean = true,
    val userEmail: String? = null,
    val connectionStatus: String? = null,
    val isTestingConnection: Boolean = false,
)

@HiltViewModel
class SettingsViewModel @Inject constructor(
    private val settingsRepository: SettingsRepository,
    private val authManager: AuthManager,
    private val transactionRepository: TransactionRepository,
) : ViewModel() {

    val state = combine(
        settingsRepository.serverUrl,
        settingsRepository.wifiOnly,
        settingsRepository.showNotifications,
    ) { url, wifi, notifications ->
        SettingsUiState(
            serverUrl = url,
            wifiOnly = wifi,
            showNotifications = notifications,
            userEmail = authManager.currentEmail,
        )
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5_000), SettingsUiState())

    private val _connectionStatus = MutableStateFlow<String?>(null)
    val connectionStatus = _connectionStatus.asStateFlow()

    private val _isTesting = MutableStateFlow(false)
    val isTesting = _isTesting.asStateFlow()

    fun setServerUrl(url: String) {
        viewModelScope.launch { settingsRepository.setServerUrl(url) }
    }

    fun setWifiOnly(enabled: Boolean) {
        viewModelScope.launch { settingsRepository.setWifiOnly(enabled) }
    }

    fun setShowNotifications(enabled: Boolean) {
        viewModelScope.launch { settingsRepository.setShowNotifications(enabled) }
    }

    fun testConnection() {
        viewModelScope.launch {
            _isTesting.value = true
            _connectionStatus.value = null
            transactionRepository.testConnection()
                .onSuccess { _connectionStatus.value = "Connected successfully." }
                .onFailure { e -> _connectionStatus.value = "Failed: ${e.message}" }
            _isTesting.value = false
        }
    }

    fun signOut(onDone: () -> Unit) {
        viewModelScope.launch {
            authManager.signOut()
            onDone()
        }
    }
}
