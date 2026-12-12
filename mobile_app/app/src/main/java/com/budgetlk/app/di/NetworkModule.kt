package com.budgetlk.app.di

import com.budgetlk.app.auth.AuthEventBus
import com.budgetlk.app.auth.AuthManager
import com.budgetlk.app.data.SettingsRepository
import com.budgetlk.app.data.remote.ApiService
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.coroutines.runBlocking
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Response
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import javax.inject.Named
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {

    @Provides
    @Singleton
    @Named("auth")
    fun provideAuthInterceptor(authManager: AuthManager): Interceptor = Interceptor { chain ->
        val token = runBlocking { authManager.getIdToken() }
        val request = if (token != null) {
            chain.request().newBuilder()
                .addHeader("Authorization", "Bearer $token")
                .build()
        } else {
            chain.request()
        }
        chain.proceed(request)
    }

    @Provides
    @Singleton
    @Named("url")
    fun provideUrlInterceptor(settingsRepository: SettingsRepository): Interceptor =
        ServerUrlInterceptor(settingsRepository)

    @Provides
    @Singleton
    fun provideAuthenticator(authManager: AuthManager): okhttp3.Authenticator =
        okhttp3.Authenticator { _, response ->
            // Already retried once — give up and force sign-out
            if (response.priorResponse != null) {
                AuthEventBus.unauthorized.tryEmit(Unit)
                return@Authenticator null
            }
            // Clear stale cache and try to get a fresh Google ID token
            authManager.clearCache()
            val freshToken = runBlocking { authManager.getIdToken() }
            if (freshToken == null) {
                AuthEventBus.unauthorized.tryEmit(Unit)
                return@Authenticator null
            }
            response.request.newBuilder()
                .header("Authorization", "Bearer $freshToken")
                .build()
        }

    @Provides
    @Singleton
    fun provideOkHttpClient(
        @Named("auth") authInterceptor: Interceptor,
        @Named("url") urlInterceptor: Interceptor,
        authenticator: okhttp3.Authenticator,
    ): OkHttpClient = OkHttpClient.Builder()
        .addInterceptor(urlInterceptor)
        .addInterceptor(authInterceptor)
        .authenticator(authenticator)
        .addInterceptor(HttpLoggingInterceptor().apply {
            level = HttpLoggingInterceptor.Level.BASIC
        })
        .build()

    @Provides
    @Singleton
    fun provideRetrofit(okHttpClient: OkHttpClient): Retrofit = Retrofit.Builder()
        .baseUrl("http://placeholder/") // replaced per-request by ServerUrlInterceptor
        .client(okHttpClient)
        .addConverterFactory(GsonConverterFactory.create())
        .build()

    @Provides
    @Singleton
    fun provideApiService(retrofit: Retrofit): ApiService =
        retrofit.create(ApiService::class.java)
}

private class ServerUrlInterceptor(
    private val settingsRepository: SettingsRepository,
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val serverUrl = runBlocking { settingsRepository.getServerUrl() }
        val parsed = serverUrl.toHttpUrlOrNull() ?: return chain.proceed(chain.request())

        val newUrl = chain.request().url.newBuilder()
            .scheme(parsed.scheme)
            .host(parsed.host)
            .port(parsed.port)
            .build()

        return chain.proceed(chain.request().newBuilder().url(newUrl).build())
    }
}
