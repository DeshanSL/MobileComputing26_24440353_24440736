package com.budgetlk.app.data

import com.budgetlk.app.data.remote.ApiService
import com.budgetlk.app.data.remote.SummaryResponse
import com.budgetlk.app.data.remote.Transaction
import com.budgetlk.app.data.remote.TransactionsResponse
import com.budgetlk.app.data.remote.UpdateCategoryRequest
import retrofit2.HttpException
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class TransactionRepository @Inject constructor(
    private val apiService: ApiService,
) {
    suspend fun getTransactions(
        from: String? = null,
        to: String? = null,
        bank: String? = null,
        type: String? = null,
        category: String? = null,
        limit: Int = 50,
        cursor: String? = null,
    ): Result<TransactionsResponse> = runCatching {
        apiService.getTransactions(from, to, bank, type, category, limit, cursor)
    }.mapUnauthorized()

    suspend fun getSummary(
        from: String? = null,
        to: String? = null,
    ): Result<SummaryResponse> = runCatching {
        apiService.getSummary(from, to)
    }.mapUnauthorized()

    suspend fun updateCategory(id: String, category: String): Result<Unit> = runCatching {
        val response = apiService.updateCategory(id, UpdateCategoryRequest(category))
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    suspend fun deleteTransaction(id: String): Result<Unit> = runCatching {
        val response = apiService.deleteTransaction(id)
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    suspend fun testConnection(): Result<Unit> = runCatching {
        val response = apiService.health()
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    private fun <T> Result<T>.mapUnauthorized(): Result<T> = this
}
