package com.budgetlk.app.ui.dashboard

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.*
import androidx.compose.material3.pulltorefresh.PullToRefreshContainer
import androidx.compose.material3.pulltorefresh.rememberPullToRefreshState
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.hilt.navigation.compose.hiltViewModel
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.budgetlk.app.data.local.ReturnableItemEntity
import com.budgetlk.app.ui.common.ChartLegend
import com.budgetlk.app.ui.common.DonutChart

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DashboardScreen(viewModel: DashboardViewModel = hiltViewModel()) {
    val state by viewModel.state.collectAsStateWithLifecycle()
    val pullRefreshState = rememberPullToRefreshState()

    if (pullRefreshState.isRefreshing) {
        LaunchedEffect(true) { viewModel.refresh() }
    }
    LaunchedEffect(state.isLoading) {
        if (!state.isLoading) pullRefreshState.endRefresh()
    }

    // Dialogs
    if (state.showAddReturnableDialog) {
        AddReturnableDialog(
            onConfirm = { desc, total, expected ->
                viewModel.addReturnable(desc, total, expected)
                viewModel.dismissAddReturnableDialog()
            },
            onDismiss = { viewModel.dismissAddReturnableDialog() },
        )
    }

    state.returnableToReturn?.let { item ->
        LogReturnDialog(
            item = item,
            onConfirm = { amount ->
                viewModel.logReturn(item, amount)
                viewModel.dismissReturnDialog()
            },
            onDismiss = { viewModel.dismissReturnDialog() },
        )
    }

    Box(Modifier.nestedScroll(pullRefreshState.nestedScrollConnection)) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text("Dashboard", style = MaterialTheme.typography.headlineMedium)

            Spacer(Modifier.height(16.dp))

            // Period selector
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Period.entries.forEach { period ->
                    FilterChip(
                        selected = state.selectedPeriod == period,
                        onClick = { viewModel.selectPeriod(period) },
                        label = { Text(period.label) },
                    )
                }
            }

            if (state.failedSmsCount > 0) {
                Spacer(Modifier.height(12.dp))
                Card(
                    modifier = Modifier.fillMaxWidth(),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.errorContainer),
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(
                            text = "${state.failedSmsCount} transaction${if (state.failedSmsCount > 1) "s" else ""} failed to sync",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onErrorContainer,
                            modifier = Modifier.weight(1f),
                        )
                        TextButton(
                            onClick = { viewModel.retryFailedSms() },
                            enabled = !state.isRetrying,
                        ) {
                            Text(if (state.isRetrying) "Retrying…" else "Retry")
                        }
                    }
                }
            }

            Spacer(Modifier.height(24.dp))

            when {
                state.isLoading -> {
                    Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                        CircularProgressIndicator()
                    }
                }

                state.error != null -> {
                    Card(
                        colors = CardDefaults.cardColors(
                            containerColor = MaterialTheme.colorScheme.errorContainer
                        )
                    ) {
                        Text(
                            text = state.error!!,
                            modifier = Modifier.padding(16.dp),
                            color = MaterialTheme.colorScheme.onErrorContainer,
                        )
                    }
                    Spacer(Modifier.height(8.dp))
                    Button(onClick = { viewModel.refresh() }) { Text("Retry") }
                }

                state.summary != null -> {
                    val summary = state.summary!!

                    // Total spending card
                    Card(
                        modifier = Modifier.fillMaxWidth(),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primary),
                    ) {
                        Column(Modifier.padding(20.dp)) {
                            Text(
                                "Total Spending",
                                style = MaterialTheme.typography.labelSmall,
                                color = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.8f),
                            )
                            Spacer(Modifier.height(4.dp))
                            Text(
                                "LKR %.2f".format(summary.total_spending),
                                style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.Bold),
                                color = MaterialTheme.colorScheme.onPrimary,
                            )
                            Text(
                                "${summary.period.from} – ${summary.period.to}",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onPrimary.copy(alpha = 0.7f),
                            )
                        }
                    }

                    Spacer(Modifier.height(24.dp))

                    // Spending by category
                    if (summary.by_category.isNotEmpty()) {
                        Text("By Category", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(12.dp))

                        val categorySlices = summary.by_category.map { it.category to it.amount.toFloat() }
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            DonutChart(
                                slices = categorySlices,
                                modifier = Modifier.size(140.dp),
                                centerLabel = "${categorySlices.size} categories",
                            )
                            Spacer(Modifier.width(16.dp))
                            ChartLegend(slices = categorySlices, modifier = Modifier.weight(1f))
                        }

                        Spacer(Modifier.height(24.dp))
                    }

                    // Spending by bank
                    if (summary.by_bank.isNotEmpty()) {
                        Text("By Bank / Card", style = MaterialTheme.typography.titleMedium)
                        Spacer(Modifier.height(12.dp))

                        summary.by_bank.forEach { item ->
                            val pct = (item.amount / summary.total_spending).toFloat()
                            Column(modifier = Modifier.padding(vertical = 4.dp)) {
                                Row {
                                    Text(item.bank, modifier = Modifier.weight(1f))
                                    Text("LKR %.0f".format(item.amount))
                                }
                                Spacer(Modifier.height(4.dp))
                                LinearProgressIndicator(
                                    progress = { pct },
                                    modifier = Modifier.fillMaxWidth(),
                                    color = MaterialTheme.colorScheme.primary,
                                )
                            }
                            Spacer(Modifier.height(4.dp))
                        }
                    }
                }

                else -> {
                    Box(
                        Modifier
                            .fillMaxWidth()
                            .padding(32.dp),
                        contentAlignment = Alignment.Center,
                    ) {
                        Text(
                            "No transactions yet.\nMessages from Sri Lankan banks will appear here after you receive them.",
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    }
                }
            }

            // ── Pending Returns section ──────────────────────────────────
            Spacer(Modifier.height(24.dp))
            HorizontalDivider()
            Spacer(Modifier.height(16.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    "Pending Returns",
                    style = MaterialTheme.typography.titleMedium,
                    modifier = Modifier.weight(1f),
                )
                FilledTonalButton(
                    onClick = { viewModel.showAddReturnableDialog() },
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Icon(
                        Icons.Default.Add,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                    )
                    Spacer(Modifier.width(4.dp))
                    Text("Add", style = MaterialTheme.typography.labelMedium)
                }
            }

            Spacer(Modifier.height(8.dp))

            if (state.returnableItems.isEmpty()) {
                Text(
                    "No pending returnable items. Tap Add to track money you've lent out.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            } else {
                state.returnableItems.forEach { item ->
                    ReturnableItemCard(
                        item = item,
                        onLogReturn = { viewModel.showReturnDialog(item) },
                        onSettle = { viewModel.settleReturnable(item.id) },
                    )
                    Spacer(Modifier.height(8.dp))
                }
            }

            Spacer(Modifier.height(24.dp))
        }

        PullToRefreshContainer(
            state = pullRefreshState,
            modifier = Modifier.align(Alignment.TopCenter),
        )
    }
}

@Composable
private fun ReturnableItemCard(
    item: ReturnableItemEntity,
    onLogReturn: () -> Unit,
    onSettle: () -> Unit,
) {
    Card(modifier = Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(
                    item.description,
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.weight(1f),
                )
                Text(
                    "LKR %.0f".format(item.totalAmount),
                    style = MaterialTheme.typography.bodyLarge,
                    fontWeight = FontWeight.Bold,
                )
            }

            Spacer(Modifier.height(6.dp))

            // Pending return amount
            if (item.pendingReturn > 0) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        "↩ LKR %.0f expected back".format(item.pendingReturn),
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.primary,
                    )
                }
            }

            // What's been returned so far
            if (item.returnedAmount > 0) {
                Text(
                    "Returned: LKR %.0f".format(item.returnedAmount),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }

            // Net spent (only show if non-zero)
            if (item.netSpent > 0.01) {
                Text(
                    "Net spent: LKR %.0f".format(item.netSpent),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                )
            }

            Spacer(Modifier.height(10.dp))

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.End,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                OutlinedButton(
                    onClick = onSettle,
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                ) {
                    Text("Settle", style = MaterialTheme.typography.labelMedium)
                }
                Spacer(Modifier.width(8.dp))
                Button(
                    onClick = onLogReturn,
                    contentPadding = PaddingValues(horizontal = 12.dp, vertical = 4.dp),
                ) {
                    Text("Log Return", style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }
}

@Composable
private fun AddReturnableDialog(
    onConfirm: (description: String, totalAmount: Double, expectedReturn: Double) -> Unit,
    onDismiss: () -> Unit,
) {
    var description by remember { mutableStateOf("") }
    var total by remember { mutableStateOf("") }
    var expectedReturn by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Add Returnable Spending") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                OutlinedTextField(
                    value = description,
                    onValueChange = { description = it },
                    label = { Text("Description (e.g. Lent to friend)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = total,
                    onValueChange = { total = it },
                    label = { Text("Total amount given (LKR)") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                OutlinedTextField(
                    value = expectedReturn,
                    onValueChange = { expectedReturn = it },
                    label = { Text("Expected return (LKR, blank = full)") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                val totalVal = total.toDoubleOrNull()
                val expVal = expectedReturn.toDoubleOrNull()
                if (totalVal != null) {
                    val spent = totalVal - (expVal ?: totalVal)
                    if (spent > 0) {
                        Text(
                            "LKR %.0f counted as spending immediately".format(spent),
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error,
                        )
                    }
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val totalVal = total.toDoubleOrNull() ?: return@Button
                    val expVal = expectedReturn.toDoubleOrNull() ?: totalVal
                    if (description.isBlank()) return@Button
                    onConfirm(description.trim(), totalVal, minOf(expVal, totalVal))
                },
                enabled = description.isNotBlank() && total.toDoubleOrNull() != null,
            ) {
                Text("Add")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel") }
        },
    )
}

@Composable
private fun LogReturnDialog(
    item: ReturnableItemEntity,
    onConfirm: (Double) -> Unit,
    onDismiss: () -> Unit,
) {
    var returnAmount by remember { mutableStateOf("") }

    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Log Return") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(item.description, style = MaterialTheme.typography.bodyLarge, fontWeight = FontWeight.SemiBold)
                Text(
                    "Given: LKR %.0f  •  Pending: LKR %.0f".format(item.totalAmount, item.pendingReturn),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                Spacer(Modifier.height(4.dp))
                OutlinedTextField(
                    value = returnAmount,
                    onValueChange = { returnAmount = it },
                    label = { Text("Amount returned (LKR)") },
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth(),
                )
                val amt = returnAmount.toDoubleOrNull()
                if (amt != null && amt > 0) {
                    val newNet = maxOf(0.0, item.totalAmount - (item.returnedAmount + amt))
                    Text(
                        "Net spent after this return: LKR %.0f".format(newNet),
                        style = MaterialTheme.typography.bodySmall,
                        color = if (newNet > 0) MaterialTheme.colorScheme.error
                               else MaterialTheme.colorScheme.primary,
                    )
                }
            }
        },
        confirmButton = {
            Button(
                onClick = {
                    val amt = returnAmount.toDoubleOrNull() ?: return@Button
                    if (amt > 0) onConfirm(amt)
                },
                enabled = returnAmount.toDoubleOrNull()?.let { it > 0 } == true,
            ) {
                Text("Confirm")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) { Text("Cancel") }
        },
    )
}
