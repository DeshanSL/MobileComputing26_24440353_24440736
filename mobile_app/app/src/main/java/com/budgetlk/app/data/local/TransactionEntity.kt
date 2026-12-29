package com.budgetlk.app.data.local

import androidx.room.Entity
import androidx.room.Index
import androidx.room.PrimaryKey
import com.budgetlk.app.data.remote.Transaction
import java.time.Instant

/** E7: local copy of a server transaction. receivedAtMs is the sortable/filterable form of receivedAt. */
@Entity(tableName = "txn_cache", indices = [Index("receivedAtMs")])
data class TransactionEntity(
    @PrimaryKey val id: String,
    val bank: String,
    val accountLast4: String?,
    val transactionType: String,
    val spendingType: String,
    val amount: Double,
    val currency: String,
    val originalAmount: Double?,
    val originalCurrency: String?,
    val merchant: String?,
    val category: String?,
    val availableBalance: Double?,
    val receivedAt: String,
    val receivedAtMs: Long,
    val rawSms: String?,
    val sender: String,
    val categoryOverridden: Boolean,
    val createdAt: String,
    val rev: Long,
)

fun Transaction.toEntity(rev: Long) = TransactionEntity(
    id = id, bank = bank, accountLast4 = account_last4, transactionType = transaction_type, spendingType = spending_type,
    amount = amount, currency = currency, originalAmount = original_amount, originalCurrency = original_currency,
    merchant = merchant, category = category, availableBalance = available_balance, receivedAt = received_at,
    receivedAtMs = runCatching { Instant.parse(received_at).toEpochMilli() }.getOrDefault(0L),
    rawSms = raw_sms, sender = sender, categoryOverridden = category_overridden, createdAt = created_at, rev = rev,
)

fun TransactionEntity.toModel() = Transaction(
    id = id, bank = bank, account_last4 = accountLast4, transaction_type = transactionType, spending_type = spendingType,
    amount = amount, currency = currency, original_amount = originalAmount, original_currency = originalCurrency,
    merchant = merchant, category = category, available_balance = availableBalance, received_at = receivedAt,
    raw_sms = rawSms, sender = sender, category_overridden = categoryOverridden, created_at = createdAt,
)

/** E7: an edit or delete made by the user that the server has not confirmed yet (works offline). */
@Entity(tableName = "pending_ops")
data class PendingOpEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val kind: String,        // "patch" or "delete"
    val txnId: String,
    val category: String?,
    val createdAt: Long,
)

@Entity(tableName = "sync_state")
data class SyncStateEntity(@PrimaryKey val key: String, val value: String)
