package com.budgetlk.app.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "returnable_items")
data class ReturnableItemEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val description: String,
    val totalAmount: Double,
    val expectedReturn: Double,
    val returnedAmount: Double = 0.0,
    val createdAt: Long = System.currentTimeMillis(),
    val isSettled: Boolean = false,
) {
    val pendingReturn: Double get() = maxOf(0.0, expectedReturn - returnedAmount)
    val netSpent: Double get() = maxOf(0.0, totalAmount - returnedAmount)
    val isActive: Boolean get() = !isSettled && pendingReturn > 0
}
