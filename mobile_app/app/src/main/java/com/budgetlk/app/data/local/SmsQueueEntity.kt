package com.budgetlk.app.data.local

import androidx.room.Entity
import androidx.room.PrimaryKey

@Entity(tableName = "sms_queue")
data class SmsQueueEntity(
    @PrimaryKey(autoGenerate = true)
    val id: Long = 0,
    val sender: String,
    val body: String,
    val receivedAt: String,
    val queuedAt: Long = System.currentTimeMillis(),
    val retryCount: Int = 0,
)
