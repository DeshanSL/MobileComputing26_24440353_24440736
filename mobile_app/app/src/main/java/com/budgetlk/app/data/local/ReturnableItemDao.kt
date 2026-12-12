package com.budgetlk.app.data.local

import androidx.room.Dao
import androidx.room.Delete
import androidx.room.Insert
import androidx.room.Query
import kotlinx.coroutines.flow.Flow

@Dao
interface ReturnableItemDao {

    @Insert
    suspend fun insert(item: ReturnableItemEntity): Long

    @Query("SELECT * FROM returnable_items WHERE isSettled = 0 ORDER BY createdAt DESC")
    fun getActiveFlow(): Flow<List<ReturnableItemEntity>>

    @Query("SELECT * FROM returnable_items WHERE isSettled = 0 ORDER BY createdAt DESC")
    suspend fun getActive(): List<ReturnableItemEntity>

    @Query("UPDATE returnable_items SET returnedAmount = returnedAmount + :amount WHERE id = :id")
    suspend fun addReturnedAmount(id: Long, amount: Double)

    @Query("UPDATE returnable_items SET isSettled = 1 WHERE id = :id")
    suspend fun settle(id: Long)

    @Delete
    suspend fun delete(item: ReturnableItemEntity)
}
