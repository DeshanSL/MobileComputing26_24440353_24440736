package com.budgetlk.app.di

import android.content.Context
import androidx.datastore.core.DataStore
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.preferencesDataStore
import androidx.room.Room
import com.budgetlk.app.data.local.AppDatabase
import com.budgetlk.app.data.local.ReturnableItemDao
import com.budgetlk.app.data.local.OutboxDao
import com.budgetlk.app.data.local.SmsQueueDao
import com.budgetlk.app.data.local.TransactionDao
import com.budgetlk.app.data.local.PendingOpDao
import com.budgetlk.app.data.local.SyncStateDao
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.android.qualifiers.ApplicationContext
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

private val Context.dataStore: DataStore<Preferences> by preferencesDataStore(name = "settings")

@Module
@InstallIn(SingletonComponent::class)
object AppModule {

    @Provides
    @Singleton
    fun provideDatabase(@ApplicationContext context: Context): AppDatabase =
        Room.databaseBuilder(context, AppDatabase::class.java, "budgetlk.db")
            .addMigrations(AppDatabase.MIGRATION_1_2, AppDatabase.MIGRATION_2_3, AppDatabase.MIGRATION_3_4)
            .build()

    @Provides
    @Singleton
    fun provideSmsQueueDao(db: AppDatabase): SmsQueueDao = db.smsQueueDao()

    @Provides
    @Singleton
    fun provideOutboxDao(db: AppDatabase): OutboxDao = db.outboxDao()

    @Provides
    @Singleton
    fun provideTransactionDao(db: AppDatabase): TransactionDao = db.transactionDao()

    @Provides
    @Singleton
    fun providePendingOpDao(db: AppDatabase): PendingOpDao = db.pendingOpDao()

    @Provides
    @Singleton
    fun provideSyncStateDao(db: AppDatabase): SyncStateDao = db.syncStateDao()

    @Provides
    @Singleton
    fun provideReturnableItemDao(db: AppDatabase): ReturnableItemDao = db.returnableItemDao()

    @Provides
    @Singleton
    fun provideDataStore(@ApplicationContext context: Context): DataStore<Preferences> =
        context.dataStore
}
