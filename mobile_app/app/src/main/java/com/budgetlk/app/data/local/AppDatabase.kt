package com.budgetlk.app.data.local

import androidx.room.Database
import androidx.room.RoomDatabase
import androidx.room.migration.Migration
import androidx.sqlite.db.SupportSQLiteDatabase

@Database(
    entities = [SmsQueueEntity::class, ReturnableItemEntity::class, OutboxEntity::class, TransactionEntity::class, PendingOpEntity::class, SyncStateEntity::class],
    version = 4,
    exportSchema = false,
)
abstract class AppDatabase : RoomDatabase() {
    abstract fun smsQueueDao(): SmsQueueDao
    abstract fun returnableItemDao(): ReturnableItemDao
    abstract fun outboxDao(): OutboxDao
    abstract fun transactionDao(): TransactionDao
    abstract fun pendingOpDao(): PendingOpDao
    abstract fun syncStateDao(): SyncStateDao

    companion object {
        // E7: transaction cache, offline edit queue, sync cursor
        val MIGRATION_3_4 = object : Migration(3, 4) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS txn_cache (
                        id TEXT NOT NULL, bank TEXT NOT NULL, accountLast4 TEXT, transactionType TEXT NOT NULL,
                        spendingType TEXT NOT NULL, amount REAL NOT NULL, currency TEXT NOT NULL, originalAmount REAL,
                        originalCurrency TEXT, merchant TEXT, category TEXT, availableBalance REAL, receivedAt TEXT NOT NULL,
                        receivedAtMs INTEGER NOT NULL, rawSms TEXT, sender TEXT NOT NULL, categoryOverridden INTEGER NOT NULL,
                        createdAt TEXT NOT NULL, rev INTEGER NOT NULL, PRIMARY KEY(id)
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE INDEX IF NOT EXISTS index_txn_cache_receivedAtMs ON txn_cache (receivedAtMs)")
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS pending_ops (
                        id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, kind TEXT NOT NULL, txnId TEXT NOT NULL,
                        category TEXT, createdAt INTEGER NOT NULL
                    )
                    """.trimIndent()
                )
                db.execSQL("CREATE TABLE IF NOT EXISTS sync_state (`key` TEXT NOT NULL, value TEXT NOT NULL, PRIMARY KEY(`key`))")
            }
        }

        val MIGRATION_2_3 = object : Migration(2, 3) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS batch_outbox (
                        id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                        sender TEXT NOT NULL,
                        body TEXT NOT NULL,
                        receivedAt TEXT NOT NULL,
                        queuedAt INTEGER NOT NULL,
                        attempts INTEGER NOT NULL DEFAULT 0
                    )
                    """.trimIndent()
                )
            }
        }

        val MIGRATION_1_2 = object : Migration(1, 2) {
            override fun migrate(db: SupportSQLiteDatabase) {
                db.execSQL(
                    """
                    CREATE TABLE IF NOT EXISTS returnable_items (
                        id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,
                        description TEXT NOT NULL,
                        totalAmount REAL NOT NULL,
                        expectedReturn REAL NOT NULL,
                        returnedAmount REAL NOT NULL DEFAULT 0.0,
                        createdAt INTEGER NOT NULL,
                        isSettled INTEGER NOT NULL DEFAULT 0
                    )
                    """.trimIndent()
                )
            }
        }
    }
}
