package com.budgetlk.app.data

import com.budgetlk.app.data.local.ReturnableItemDao
import com.budgetlk.app.data.local.ReturnableItemEntity
import kotlinx.coroutines.flow.Flow
import javax.inject.Inject
import javax.inject.Singleton

@Singleton
class ReturnableRepository @Inject constructor(
    private val dao: ReturnableItemDao,
) {
    val activeItems: Flow<List<ReturnableItemEntity>> = dao.getActiveFlow()

    suspend fun add(description: String, totalAmount: Double, expectedReturn: Double) {
        dao.insert(
            ReturnableItemEntity(
                description = description,
                totalAmount = totalAmount,
                expectedReturn = expectedReturn,
            )
        )
    }

    suspend fun logReturn(id: Long, additionalAmount: Double) {
        dao.addReturnedAmount(id, additionalAmount)
    }

    suspend fun settle(id: Long) {
        dao.settle(id)
    }

    suspend fun delete(item: ReturnableItemEntity) {
        dao.delete(item)
    }

    suspend fun getPendingTotal(): Double =
        dao.getActive().sumOf { it.pendingReturn }
}
