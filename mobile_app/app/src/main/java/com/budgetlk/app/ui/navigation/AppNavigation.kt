package com.budgetlk.app.ui.navigation

import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Home
import androidx.compose.material.icons.filled.List
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.navigation.NavDestination.Companion.hierarchy
import androidx.navigation.NavGraph.Companion.findStartDestination
import androidx.navigation.compose.NavHost
import androidx.navigation.compose.composable
import androidx.navigation.compose.currentBackStackEntryAsState
import androidx.navigation.compose.rememberNavController
import com.budgetlk.app.auth.AuthEventBus
import com.budgetlk.app.auth.AuthManager
import com.budgetlk.app.ui.auth.LoginScreen
import com.budgetlk.app.ui.dashboard.DashboardScreen
import com.budgetlk.app.ui.settings.SettingsScreen
import com.budgetlk.app.ui.transactions.TransactionDetailScreen
import com.budgetlk.app.ui.transactions.TransactionListScreen

sealed class Screen(val route: String) {
    object Login : Screen("login")
    object Dashboard : Screen("dashboard")
    object Transactions : Screen("transactions")
    object TransactionDetail : Screen("transaction/{id}") {
        fun build(id: String) = "transaction/$id"
    }
    object Settings : Screen("settings")
}

private data class NavItem(val screen: Screen, val label: String, val icon: ImageVector)

private val bottomNavItems = listOf(
    NavItem(Screen.Dashboard, "Dashboard", Icons.Default.Home),
    NavItem(Screen.Transactions, "Transactions", Icons.Default.List),
    NavItem(Screen.Settings, "Settings", Icons.Default.Settings),
)

private val bottomNavRoutes = bottomNavItems.map { it.screen.route }.toSet()

@Composable
fun AppNavigation(authManager: AuthManager) {
    val navController = rememberNavController()
    val startDestination = if (authManager.isSignedIn) Screen.Dashboard.route else Screen.Login.route

    // Handle global 401 → navigate to login from anywhere
    LaunchedEffect(Unit) {
        AuthEventBus.unauthorized.collect {
            authManager.signOut()
            navController.navigate(Screen.Login.route) {
                popUpTo(0) { inclusive = true }
            }
        }
    }

    val navBackStackEntry by navController.currentBackStackEntryAsState()
    val currentRoute = navBackStackEntry?.destination?.route
    val showBottomBar = currentRoute in bottomNavRoutes

    Scaffold(
        bottomBar = {
            if (showBottomBar) {
                NavigationBar {
                    val currentDestination = navBackStackEntry?.destination
                    bottomNavItems.forEach { item ->
                        NavigationBarItem(
                            selected = currentDestination?.hierarchy?.any { it.route == item.screen.route } == true,
                            onClick = {
                                navController.navigate(item.screen.route) {
                                    popUpTo(navController.graph.findStartDestination().id) { saveState = true }
                                    launchSingleTop = true
                                    restoreState = true
                                }
                            },
                            icon = { Icon(item.icon, contentDescription = item.label) },
                            label = { Text(item.label) },
                        )
                    }
                }
            }
        }
    ) { innerPadding ->
        NavHost(
            navController = navController,
            startDestination = startDestination,
            modifier = Modifier.padding(innerPadding),
        ) {
            composable(Screen.Login.route) {
                LoginScreen(
                    onSignedIn = {
                        navController.navigate(Screen.Dashboard.route) {
                            popUpTo(Screen.Login.route) { inclusive = true }
                        }
                    }
                )
            }

            composable(Screen.Dashboard.route) {
                DashboardScreen()
            }

            composable(Screen.Transactions.route) {
                TransactionListScreen(
                    onTransactionClick = { id ->
                        navController.navigate(Screen.TransactionDetail.build(id))
                    }
                )
            }

            composable(Screen.TransactionDetail.route) { backStackEntry ->
                val id = backStackEntry.arguments?.getString("id") ?: return@composable
                TransactionDetailScreen(
                    transactionId = id,
                    onBack = { navController.popBackStack() },
                )
            }

            composable(Screen.Settings.route) {
                SettingsScreen(
                    onSignOut = {
                        navController.navigate(Screen.Login.route) {
                            popUpTo(0) { inclusive = true }
                        }
                    }
                )
            }
        }
    }
}
