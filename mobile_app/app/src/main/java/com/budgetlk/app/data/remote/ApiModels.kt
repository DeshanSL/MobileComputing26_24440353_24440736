package com.budgetlk.app.data.remote

import com.google.gson.annotations.SerializedName

data class SmsPayload(
    val sender: String,
    val body: String,
    val received_at: String,
    val device_id: String,
)

data class Transaction(
    val id: String,
    val bank: String,
    val account_last4: String?,
    val transaction_type: String,
    val spending_type: String,
    val amount: Double,
    val currency: String,
    val original_amount: Double?,
    val original_currency: String?,
    val merchant: String?,
    val category: String?,
    val available_balance: Double?,
    val received_at: String,
    val raw_sms: String?,
    val sender: String,
    val category_overridden: Boolean,
    val created_at: String,
) {
    val isSpending: Boolean get() = spending_type == "spending"
    val displayAmount: String get() {
        val lkr = "LKR %.2f".format(amount)
        return if (original_amount != null && original_currency != null)
            "$lkr (${original_currency} %.2f)".format(original_amount)
        else lkr
    }
    val displayLabel: String get() = merchant ?: bank
}

data class TransactionsResponse(
    val data: List<Transaction>,
    val next_cursor: String?,
    val has_more: Boolean,
)

data class SummaryResponse(
    val period: Period,
    val total_spending: Double,
    val by_category: List<CategoryAmount>,
    val by_bank: List<BankAmount>,
)

data class Period(val from: String, val to: String)

data class CategoryAmount(val category: String, val amount: Double)

data class BankAmount(val bank: String, val amount: Double)

data class UpdateCategoryRequest(val category: String)
