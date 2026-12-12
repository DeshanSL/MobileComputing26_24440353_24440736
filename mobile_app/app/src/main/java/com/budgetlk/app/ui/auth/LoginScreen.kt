package com.budgetlk.app.ui.auth

import android.app.Activity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.budgetlk.app.auth.AuthManager
import android.util.Log
import com.google.android.gms.auth.api.signin.GoogleSignIn
import com.google.android.gms.auth.api.signin.GoogleSignInStatusCodes
import com.google.android.gms.common.api.ApiException
import dagger.hilt.android.EntryPointAccessors
import javax.inject.Inject

private const val TAG = "BudgetLK_Auth"

@Composable
fun LoginScreen(
    onSignedIn: () -> Unit,
    viewModel: LoginViewModel = hiltViewModel(),
) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val context = LocalContext.current

    // Retrieve AuthManager from Hilt's entry point
    val authManager = remember {
        EntryPointAccessors.fromApplication<AuthManagerEntryPoint>(
            context.applicationContext
        ).authManager()
    }

    val launcher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.StartActivityForResult()
    ) { result ->
        Log.d(TAG, "Sign-in result: resultCode=${result.resultCode}")
        if (result.resultCode == Activity.RESULT_OK) {
            try {
                val account = GoogleSignIn.getSignedInAccountFromIntent(result.data)
                    .getResult(ApiException::class.java)
                Log.d(TAG, "Sign-in OK: email=${account.email} idToken=${account.idToken?.take(20)}...")
                viewModel.onSignInResult(account.idToken, onSuccess = onSignedIn)
            } catch (e: ApiException) {
                Log.e(TAG, "Sign-in ApiException (RESULT_OK): code=${e.statusCode} msg=${e.message}", e)
                val msg = when (e.statusCode) {
                    GoogleSignInStatusCodes.SIGN_IN_CANCELLED -> "Sign-in was cancelled."
                    GoogleSignInStatusCodes.NETWORK_ERROR -> "Network error. Check your connection."
                    else -> "Sign-in failed (code ${e.statusCode}): ${e.message}"
                }
                viewModel.onSignInResult(null, errorMessage = msg)
            }
        } else {
            val msg = try {
                GoogleSignIn.getSignedInAccountFromIntent(result.data)
                    .getResult(ApiException::class.java)
                Log.d(TAG, "Sign-in cancelled by user")
                "Sign-in cancelled."
            } catch (e: ApiException) {
                Log.e(TAG, "Sign-in ApiException (RESULT_CANCELED): code=${e.statusCode} msg=${e.message}", e)
                when (e.statusCode) {
                    GoogleSignInStatusCodes.SIGN_IN_CANCELLED -> "Sign-in was cancelled."
                    GoogleSignInStatusCodes.NETWORK_ERROR -> "Network error. Check your connection."
                    else -> "Sign-in failed (code ${e.statusCode})."
                }
            }
            viewModel.onSignInResult(null, errorMessage = msg)
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .padding(32.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
    ) {
        Text(
            text = "SpendTracked",
            style = MaterialTheme.typography.headlineLarge,
            color = MaterialTheme.colorScheme.primary,
        )

        Spacer(Modifier.height(8.dp))

        Text(
            text = "Track all your Sri Lankan bank transactions in one place",
            style = MaterialTheme.typography.bodyLarge,
            textAlign = TextAlign.Center,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )

        Spacer(Modifier.height(48.dp))

        if (state.isLoading) {
            CircularProgressIndicator()
        } else {
            Button(
                onClick = { launcher.launch(authManager.client.signInIntent) },
                modifier = Modifier
                    .fillMaxWidth()
                    .height(52.dp),
            ) {
                Text("Sign in with Google")
            }
        }

        state.error?.let { error ->
            Spacer(Modifier.height(16.dp))
            Card(
                colors = CardDefaults.cardColors(
                    containerColor = MaterialTheme.colorScheme.errorContainer
                )
            ) {
                Text(
                    text = error,
                    modifier = Modifier.padding(12.dp),
                    color = MaterialTheme.colorScheme.onErrorContainer,
                    style = MaterialTheme.typography.bodyMedium,
                )
            }
        }
    }
}

@dagger.hilt.EntryPoint
@dagger.hilt.InstallIn(dagger.hilt.components.SingletonComponent::class)
interface AuthManagerEntryPoint {
    fun authManager(): AuthManager
}
