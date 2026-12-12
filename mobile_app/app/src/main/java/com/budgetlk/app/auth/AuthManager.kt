package com.budgetlk.app.auth

import android.content.Context
import com.budgetlk.app.BuildConfig
import com.budgetlk.app.R
import com.google.android.gms.auth.api.signin.GoogleSignIn
import com.google.android.gms.auth.api.signin.GoogleSignInAccount
import com.google.android.gms.auth.api.signin.GoogleSignInClient
import com.google.android.gms.auth.api.signin.GoogleSignInOptions
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.tasks.await
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class AuthManager @Inject constructor(
    @ApplicationContext private val context: Context,
) {
    val client: GoogleSignInClient by lazy {
        val gso = GoogleSignInOptions.Builder(GoogleSignInOptions.DEFAULT_SIGN_IN)
            .requestIdToken(context.getString(R.string.web_client_id))
            .requestEmail()
            .build()
        GoogleSignIn.getClient(context, gso)
    }

    // Experiment builds only: a non-empty static token replaces Google Sign-In (release builds have "")
    private val staticToken: String? = BuildConfig.EXP_STATIC_TOKEN.ifEmpty { null }

    val isSignedIn: Boolean
        get() = staticToken != null || GoogleSignIn.getLastSignedInAccount(context) != null

    val currentEmail: String?
        get() = if (staticToken != null) "experiment@local" else GoogleSignIn.getLastSignedInAccount(context)?.email

    // Cached token with expiry to avoid hitting Google servers on every request
    private var cachedToken: String? = null
    private var tokenExpiry: Long = 0L

    suspend fun getIdToken(): String? {
        staticToken?.let { return it }
        val now = System.currentTimeMillis()
        if (cachedToken != null && tokenExpiry > now + 5 * 60 * 1000) {
            return cachedToken
        }
        return try {
            val account: GoogleSignInAccount = client.silentSignIn().await()
            cachedToken = account.idToken
            tokenExpiry = now + 60 * 60 * 1000 // tokens expire after 1 hour
            cachedToken
        } catch (e: Exception) {
            null
        }
    }

    fun clearCache() {
        cachedToken = null
        tokenExpiry = 0L
    }

    suspend fun signOut() {
        if (staticToken != null) return
        cachedToken = null
        tokenExpiry = 0L
        client.signOut().await()
    }
}

// App-wide event bus for auth failures from deep inside the call stack
object AuthEventBus {
    val unauthorized = kotlinx.coroutines.flow.MutableSharedFlow<Unit>(extraBufferCapacity = 1)
}
