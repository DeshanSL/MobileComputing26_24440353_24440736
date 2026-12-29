package com.budgetlk.app.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey

/** E2 batching outbox: SMS waiting for the next batch flush. Separate from sms_queue, which holds failed single sends. */
@Entity(tableName = "batch_outbox")
data class OutboxEntity(
    @PrimaryKey(autoGenerate = true) val id: Long = 0,
    val sender: String,
    val body: String,
    val receivedAt: String,
    val queuedAt: Long = System.currentTimeMillis(),
    val attempts: Int = 0,
)
