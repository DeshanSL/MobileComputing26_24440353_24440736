package com.budgetlk.app.data

import android.content.Context
import com.budgetlk.app.data.local.PendingOpDao
import com.budgetlk.app.data.local.PendingOpEntity
import com.budgetlk.app.data.local.SyncStateDao
import com.budgetlk.app.data.local.SyncStateEntity
import com.budgetlk.app.data.local.TransactionDao
import com.budgetlk.app.data.local.toEntity
import com.budgetlk.app.data.local.toModel
import com.budgetlk.app.data.remote.ApiService
import com.budgetlk.app.data.remote.BankAmount
import com.budgetlk.app.data.remote.CategoryAmount
import com.budgetlk.app.data.remote.Period
import com.budgetlk.app.data.remote.SummaryResponse
import com.budgetlk.app.data.remote.Transaction
import com.budgetlk.app.data.remote.TransactionsResponse
import com.budgetlk.app.data.remote.UpdateCategoryRequest
import com.budgetlk.app.sms.ExpConfig
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import retrofit2.HttpException
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneOffset
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Offline-first transaction access (E7).
 *  - Reads (list, summary) come from the local Room copy; `sync()` brings it up to date with the server's change feed.
 *  - Edits and deletes are applied locally at once and queued; `sync()` sends them first (works offline, retried later).
 *  - If the server has no change feed (404/501, e.g. the Firestore deployment) or the experiment switch `cache` is off,
 *    everything falls back to the original network-only behaviour.
 */
@Singleton
class TransactionRepository @Inject constructor(
    @ApplicationContext private val context: Context,
    private val apiService: ApiService,
    private val dao: TransactionDao,
    private val pendingDao: PendingOpDao,
    private val syncDao: SyncStateDao,
) {
    sealed class SyncOutcome {
        data class Done(val changed: Boolean) : SyncOutcome()
        object Offline : SyncOutcome()
        object Unsupported : SyncOutcome()
        object Failed : SyncOutcome()
    }

    private val syncMutex = Mutex()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile private var serverHasNoFeed = false

    /** "cache" or "network": where the last list/summary call was served from (for the experiment log). */
    @Volatile var lastSource: String = "network"
        private set

    fun cacheActive(): Boolean = ExpConfig.get(context).cache && !serverHasNoFeed

    suspend fun getTransactions(
        from: String? = null,
        to: String? = null,
        bank: String? = null,
        type: String? = null,
        category: String? = null,
        limit: Int = 50,
        cursor: String? = null,
    ): Result<TransactionsResponse> = runCatching {
        if (cacheActive()) {
            if (syncDao.get(CURSOR) == null) sync() // first run: nothing cached yet, so fetch before showing anything
            if (cacheActive()) {
                lastSource = "cache"
                val (fromMs, toMs) = range(from, to)
                val offset = cursor?.toIntOrNull() ?: 0
                val rows = dao.page(fromMs, toMs, bank, type, category, limit + 1, offset)
                val hasMore = rows.size > limit
                return@runCatching TransactionsResponse(
                    data = rows.take(limit).map { it.toModel() },
                    next_cursor = if (hasMore) (offset + limit).toString() else null,
                    has_more = hasMore,
                )
            }
        }
        lastSource = "network"
        apiService.getTransactions(from, to, bank, type, category, limit, cursor)
    }.mapUnauthorized()

    suspend fun getSummary(
        from: String? = null,
        to: String? = null,
    ): Result<SummaryResponse> = runCatching {
        if (cacheActive()) {
            if (syncDao.get(CURSOR) == null) sync()
            if (cacheActive()) {
                lastSource = "cache"
                val (fromMs, toMs) = range(from, to)
                val rows = dao.spendingBetween(fromMs, toMs)
                return@runCatching SummaryResponse(
                    period = Period(Instant.ofEpochMilli(fromMs).atZone(ZoneOffset.UTC).toLocalDate().toString(), Instant.ofEpochMilli(toMs).atZone(ZoneOffset.UTC).toLocalDate().toString()),
                    total_spending = rows.sumOf { it.amount },
                    by_category = rows.groupBy { it.category ?: "Other" }.map { (k, v) -> CategoryAmount(k, v.sumOf { it.amount }) }.sortedByDescending { it.amount },
                    by_bank = rows.groupBy { it.bank }.map { (k, v) -> BankAmount(k, v.sumOf { it.amount }) }.sortedByDescending { it.amount },
                )
            }
        }
        lastSource = "network"
        apiService.getSummary(from, to)
    }.mapUnauthorized()

    suspend fun updateCategory(id: String, category: String): Result<Unit> = runCatching {
        if (cacheActive()) {
            dao.setCategory(id, category)
            pendingDao.insert(PendingOpEntity(kind = "patch", txnId = id, category = category, createdAt = System.currentTimeMillis()))
            scope.launch { sync() }
            return@runCatching
        }
        val response = apiService.updateCategory(id, UpdateCategoryRequest(category))
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    suspend fun deleteTransaction(id: String): Result<Unit> = runCatching {
        if (cacheActive()) {
            dao.deleteAll(listOf(id))
            pendingDao.insert(PendingOpEntity(kind = "delete", txnId = id, category = null, createdAt = System.currentTimeMillis()))
            scope.launch { sync() }
            return@runCatching
        }
        val response = apiService.deleteTransaction(id)
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    suspend fun testConnection(): Result<Unit> = runCatching {
        val response = apiService.health()
        if (!response.isSuccessful) throw HttpException(response)
    }.mapUnauthorized()

    /** Send queued edits, then pull the change feed until the cache is current. Safe to call often; calls are serialised. */
    suspend fun sync(): SyncOutcome = syncMutex.withLock {
        if (!ExpConfig.get(context).cache || serverHasNoFeed) return SyncOutcome.Unsupported
        try {
            // 1. queued edits first, in order; stop at the first one that cannot be delivered (the pull would otherwise overwrite it)
            for (op in pendingDao.all()) {
                val code = if (op.kind == "patch") apiService.updateCategory(op.txnId, UpdateCategoryRequest(op.category ?: "")).code()
                else apiService.deleteTransaction(op.txnId).code()
                val finished = code in 200..299 || code == 404 /* already gone on the server: nothing left to do */ || (code in 400..499 && code != 401 && code != 429)
                if (!finished) return SyncOutcome.Failed
                pendingDao.delete(op.id)
            }
            // 2. pull
            var changed = false
            var cursor = syncDao.get(CURSOR)
            while (true) {
                val r = apiService.getChanges(cursor, PAGE)
                when {
                    r.code() == 404 || r.code() == 501 -> { serverHasNoFeed = true; return SyncOutcome.Unsupported }
                    r.code() == 410 -> { dao.clear(); syncDao.remove(CURSOR); cursor = null; changed = true; continue } // cursor too old: start over
                    !r.isSuccessful -> return SyncOutcome.Failed
                }
                val body = r.body() ?: return SyncOutcome.Failed
                val upserts = body.changes.filter { it.op == "upsert" && it.txn != null }.map { it.txn!!.toEntity(it.rev) }
                val deletes = body.changes.filter { it.op == "delete" && it.id != null }.map { it.id!! }
                if (upserts.isNotEmpty()) dao.upsertAll(upserts)
                if (deletes.isNotEmpty()) dao.deleteAll(deletes)
                if (body.changes.isNotEmpty()) changed = true
                cursor = body.next_cursor
                syncDao.put(SyncStateEntity(CURSOR, cursor)) // after applying: a crash in between only re-applies the same changes
                if (!body.has_more) break
            }
            SyncOutcome.Done(changed)
        } catch (e: IOException) {
            SyncOutcome.Offline
        } catch (e: Exception) {
            SyncOutcome.Failed
        }
    }

    suspend fun pendingCount(): Int = pendingDao.count()

    /** Same defaults and day rules as the server: dates are UTC days, "to" runs to the end of its day. */
    private fun range(from: String?, to: String?): Pair<Long, Long> {
        fun parse(v: String?, endOfDay: Boolean, fallback: Long): Long {
            if (v == null) return fallback
            return runCatching {
                val d = LocalDate.parse(v).atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli()
                if (endOfDay) d + 86_400_000L - 1 else d
            }.recoverCatching { Instant.parse(v).toEpochMilli() }.getOrDefault(fallback)
        }
        val now = System.currentTimeMillis()
        val to2 = parse(to, true, LocalDate.now(ZoneOffset.UTC).plusDays(1).atStartOfDay(ZoneOffset.UTC).toInstant().toEpochMilli() - 1)
        return parse(from, false, now - 30L * 86_400_000L) to to2
    }

    private fun <T> Result<T>.mapUnauthorized(): Result<T> = this

    private companion object {
        const val CURSOR = "cursor"
        const val PAGE = 200
    }
}
