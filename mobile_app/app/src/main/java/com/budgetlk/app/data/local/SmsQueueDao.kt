package com.budgetlk.app.data.local

import androidx.room.*
import kotlinx.coroutines.flow.Flow

@Dao
interface SmsQueueDao {
    @Insert
    suspend fun enqueue(entity: SmsQueueEntity): Long

    @Query("SELECT * FROM sms_queue ORDER BY queuedAt ASC")
    suspend fun getAll(): List<SmsQueueEntity>

    @Query("SELECT * FROM sms_queue ORDER BY queuedAt ASC")
    fun getAllFlow(): Flow<List<SmsQueueEntity>>

    @Query("DELETE FROM sms_queue WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("UPDATE sms_queue SET retryCount = retryCount + 1 WHERE id = :id")
    suspend fun incrementRetry(id: Long)

    @Query("DELETE FROM sms_queue WHERE queuedAt < :cutoffMs")
    suspend fun deleteOlderThan(cutoffMs: Long)
}
