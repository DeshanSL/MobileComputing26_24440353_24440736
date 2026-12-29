package com.budgetlk.app.data.remote

import com.google.gson.JsonObject
import retrofit2.Response
import retrofit2.http.*

interface ApiService {

    @POST("sms")
    suspend fun submitSms(@Body payload: SmsPayload)

    @POST("sms/batch")
    suspend fun submitSmsBatch(@Body payload: BatchPayload): BatchResponse

    @GET("transactions")
    suspend fun getTransactions(
        @Query("from") from: String? = null,
        @Query("to") to: String? = null,
        @Query("bank") bank: String? = null,
        @Query("type") type: String? = null,
        @Query("category") category: String? = null,
        @Query("limit") limit: Int? = null,
        @Query("cursor") cursor: String? = null,
    ): TransactionsResponse

    // E7: 200 = changes since the cursor, 410 = cursor too old (full resync), 404/501 = server has no change feed
    @GET("transactions/changes")
    suspend fun getChanges(
        @Query("cursor") cursor: String? = null,
        @Query("limit") limit: Int? = null,
    ): Response<ChangesResponse>

    @GET("transactions/summary")
    suspend fun getSummary(
        @Query("from") from: String? = null,
        @Query("to") to: String? = null,
    ): SummaryResponse

    @PATCH("transactions/{id}")
    suspend fun updateCategory(
        @Path("id") id: String,
        @Body request: UpdateCategoryRequest,
    ): Response<JsonObject>

    @DELETE("transactions/{id}")
    suspend fun deleteTransaction(@Path("id") id: String): Response<Unit>

    @GET("health")
    suspend fun health(): Response<JsonObject>
}
