package com.budgetlk.app.data

import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.map
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class SettingsRepository @Inject constructor(
    private val dataStore: DataStore<Preferences>,
) {
    companion object {
        val SERVER_URL = stringPreferencesKey("server_url")
        val WIFI_ONLY = booleanPreferencesKey("wifi_only")
        val SHOW_NOTIFICATIONS = booleanPreferencesKey("show_notifications")
        val ONBOARDING_COMPLETE = booleanPreferencesKey("onboarding_complete")

        // Default points to Android emulator localhost; change to real server after setup
        const val DEFAULT_SERVER_URL = "http://192.168.0.199:3131"
    }

    val serverUrl: Flow<String> = dataStore.data.map { it[SERVER_URL] ?: DEFAULT_SERVER_URL }
    val wifiOnly: Flow<Boolean> = dataStore.data.map { it[WIFI_ONLY] ?: false }
    val showNotifications: Flow<Boolean> = dataStore.data.map { it[SHOW_NOTIFICATIONS] ?: true }
    val onboardingComplete: Flow<Boolean> = dataStore.data.map { it[ONBOARDING_COMPLETE] ?: false }

    suspend fun getServerUrl(): String = serverUrl.first()

    suspend fun setServerUrl(url: String) {
        dataStore.edit { it[SERVER_URL] = url.trimEnd('/') }
    }

    suspend fun setWifiOnly(enabled: Boolean) {
        dataStore.edit { it[WIFI_ONLY] = enabled }
    }

    suspend fun setShowNotifications(enabled: Boolean) {
        dataStore.edit { it[SHOW_NOTIFICATIONS] = enabled }
    }

    suspend fun setOnboardingComplete() {
        dataStore.edit { it[ONBOARDING_COMPLETE] = true }
    }
}
