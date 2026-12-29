package com.budgetlk.app.data.local

import androidx.room.Dao
import androidx.room.Insert
import androidx.room.OnConflictStrategy
import androidx.room.Query

@Dao
interface TransactionDao {
    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun upsertAll(rows: List<TransactionEntity>)

    @Query("DELETE FROM txn_cache WHERE id IN (:ids)")
    suspend fun deleteAll(ids: List<String>)

    @Query("DELETE FROM txn_cache")
    suspend fun clear()

    @Query("UPDATE txn_cache SET category = :category, categoryOverridden = 1 WHERE id = :id")
    suspend fun setCategory(id: String, category: String)

    @Query("SELECT COUNT(*) FROM txn_cache")
    suspend fun count(): Int

    @Query(
        """
        SELECT * FROM txn_cache
        WHERE receivedAtMs BETWEEN :fromMs AND :toMs
          AND (:bank IS NULL OR LOWER(bank) = LOWER(:bank))
          AND (:type IS NULL OR spendingType = :type)
          AND (:category IS NULL OR LOWER(IFNULL(category, '')) = LOWER(:category))
        ORDER BY receivedAtMs DESC, id ASC
        LIMIT :limit OFFSET :offset
        """
    )
    suspend fun page(fromMs: Long, toMs: Long, bank: String?, type: String?, category: String?, limit: Int, offset: Int): List<TransactionEntity>

    @Query("SELECT * FROM txn_cache WHERE receivedAtMs BETWEEN :fromMs AND :toMs AND spendingType NOT IN ('transfer', 'credit_card_payment', 'incoming')")
    suspend fun spendingBetween(fromMs: Long, toMs: Long): List<TransactionEntity>
}

@Dao
interface PendingOpDao {
    @Insert
    suspend fun insert(op: PendingOpEntity): Long

    @Query("SELECT * FROM pending_ops ORDER BY id ASC")
    suspend fun all(): List<PendingOpEntity>

    @Query("DELETE FROM pending_ops WHERE id = :id")
    suspend fun delete(id: Long)

    @Query("SELECT COUNT(*) FROM pending_ops")
    suspend fun count(): Int
}

@Dao
interface SyncStateDao {
    @Query("SELECT value FROM sync_state WHERE `key` = :key")
    suspend fun get(key: String): String?

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    suspend fun put(row: SyncStateEntity)

    @Query("DELETE FROM sync_state WHERE `key` = :key")
    suspend fun remove(key: String)
}
