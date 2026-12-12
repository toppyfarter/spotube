package com.streamvault.app.data

import android.content.Context
import android.os.Environment
import androidx.core.app.NotificationManagerCompat
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.map

private val Context.dataStore by preferencesDataStore(name = "settings")

data class AppSettings(
    val darkTheme: Boolean = true,
    val tier: String = "default",
    val autoDetect: Boolean = false,
    val mode: String = "audio",
    val audioFormat: String = "mp3",
    val videoFormat: String = "mp4",
    val searchStyle: String = "strict",
    val musicDir: String = "${Environment.DIRECTORY_MUSIC}/StreamVault"
)

class SettingsStore(private val context: Context) {

    private object Keys {
        val DARK_THEME = booleanPreferencesKey("dark_theme")
        val TIER = stringPreferencesKey("tier")
        val AUTO_DETECT = booleanPreferencesKey("auto_detect")
        val MODE = stringPreferencesKey("mode")
        val AUDIO_FORMAT = stringPreferencesKey("audio_format")
        val VIDEO_FORMAT = stringPreferencesKey("video_format")
        val SEARCH_STYLE = stringPreferencesKey("search_style")
    }

    val flow: Flow<AppSettings> = context.dataStore.data.map { prefs ->
        val notifOn = NotificationManagerCompat.from(context).areNotificationsEnabled()
        val savedAuto = prefs[Keys.AUTO_DETECT] ?: false
        AppSettings(
            darkTheme = prefs[Keys.DARK_THEME] ?: true,
            tier = prefs[Keys.TIER] ?: "default",
            autoDetect = savedAuto && notifOn,
            mode = prefs[Keys.MODE] ?: "audio",
            audioFormat = prefs[Keys.AUDIO_FORMAT] ?: "mp3",
            videoFormat = prefs[Keys.VIDEO_FORMAT] ?: "mp4",
            searchStyle = prefs[Keys.SEARCH_STYLE] ?: "strict"
        )
    }

    suspend fun setAutoDetect(enabled: Boolean): Boolean {
        if (enabled && !NotificationManagerCompat.from(context).areNotificationsEnabled()) {
            context.dataStore.edit { it[Keys.AUTO_DETECT] = false }
            return false
        }
        context.dataStore.edit { it[Keys.AUTO_DETECT] = enabled }
        return true
    }

    suspend fun setDarkTheme(dark: Boolean) {
        context.dataStore.edit { it[Keys.DARK_THEME] = dark }
    }

    suspend fun setMode(mode: String) {
        context.dataStore.edit { it[Keys.MODE] = mode }
    }
}
