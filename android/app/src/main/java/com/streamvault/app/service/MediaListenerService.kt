package com.streamvault.app.service

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.media.MediaMetadata
import android.media.session.MediaSessionManager
import android.net.Uri
import android.os.Build
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.streamvault.app.MainActivity
import com.streamvault.app.data.SettingsStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class MediaListenerService : NotificationListenerService() {

    companion object {
        const val CHANNEL_ID = "streamvault_alerts"
        const val EXTRA_URL = "url"
        const val EXTRA_TITLE = "title"
        const val EXTRA_ARTIST = "artist"
        const val EXTRA_SOURCE = "source"
        const val EXTRA_PLAYLIST = "playlist"

        private val PACKAGES = setOf(
            "com.spotify.music",
            "com.google.android.youtube",
            "com.google.android.apps.youtube.music"
        )
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var lastKey = ""

    override fun onCreate() {
        super.onCreate()
        createChannel()
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val pkg = sbn?.packageName ?: return
        if (pkg !in PACKAGES) return

        scope.launch {
            val settings = SettingsStore(applicationContext).flow.first()
            if (!settings.autoDetect) return@launch
            if (!NotificationManagerCompat.from(applicationContext).areNotificationsEnabled()) return@launch

            val extras = sbn.notification.extras
            val notifTitle = extras.getCharSequence("android.title")?.toString().orEmpty()
            val notifText = extras.getCharSequence("android.text")?.toString().orEmpty()
            val notifSub = extras.getCharSequence("android.subText")?.toString().orEmpty()

            val session = readSession(pkg)
            val title = session?.first?.ifBlank { notifTitle } ?: notifTitle
            val artist = session?.second?.ifBlank { notifText } ?: notifText
            val album = session?.third?.ifBlank { notifSub } ?: notifSub

            if (title.isBlank()) return@launch

            val source = if (pkg == "com.spotify.music") "spotify" else "youtube"
            val isPlaylist = album.contains("playlist", ignoreCase = true) ||
                album.contains("mix", ignoreCase = true) ||
                album.contains("album", ignoreCase = true)

            val key = "$pkg|$title|$artist|$album"
            if (key == lastKey) return@launch
            lastKey = key

            val url = buildUrl(source, title, artist, album, isPlaylist)
            showAlert(url, title, artist, source, isPlaylist)
        }
    }

    private fun readSession(pkg: String): Triple<String, String, String>? {
        return try {
            val msm = getSystemService(Context.MEDIA_SESSION_SERVICE) as? MediaSessionManager ?: return null
            val cn = ComponentName(this, MediaListenerService::class.java)
            val ctrl = msm.getActiveSessions(cn).firstOrNull { it.packageName == pkg } ?: return null
            val meta = ctrl.metadata ?: return null
            Triple(
                meta.getString(MediaMetadata.METADATA_KEY_TITLE).orEmpty(),
                meta.getString(MediaMetadata.METADATA_KEY_ARTIST).orEmpty(),
                meta.getString(MediaMetadata.METADATA_KEY_ALBUM).orEmpty()
            )
        } catch (_: SecurityException) {
            null
        }
    }

    private fun buildUrl(
        source: String,
        title: String,
        artist: String,
        album: String,
        isPlaylist: Boolean
    ): String {
        val q = Uri.encode(if (isPlaylist && album.isNotBlank()) album else "$artist $title".trim())
        return if (source == "spotify") {
            "https://open.spotify.com/search/$q"
        } else {
            "https://www.youtube.com/results?search_query=$q"
        }
    }

    private fun showAlert(
        url: String,
        title: String,
        artist: String,
        source: String,
        isPlaylist: Boolean
    ) {
        val uri = Uri.Builder()
            .scheme("streamvault")
            .authority("confirm")
            .appendQueryParameter("url", url)
            .appendQueryParameter("title", title)
            .appendQueryParameter("artist", artist)
            .appendQueryParameter("source", source)
            .appendQueryParameter("playlist", isPlaylist.toString())
            .build()

        val intent = Intent(Intent.ACTION_VIEW, uri, this, MainActivity::class.java).apply {
            flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP
            putExtra(EXTRA_URL, url)
            putExtra(EXTRA_TITLE, title)
            putExtra(EXTRA_ARTIST, artist)
            putExtra(EXTRA_SOURCE, source)
            putExtra(EXTRA_PLAYLIST, isPlaylist)
        }

        val pi = PendingIntent.getActivity(
            this,
            url.hashCode(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val appName = if (source == "spotify") "Spotify" else "YouTube"
        val kind = if (isPlaylist) "playlist" else "song"
        val notif = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setContentTitle("$appName $kind: $title")
            .setContentText("Tap to confirm download to Music/StreamVault")
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setContentIntent(pi)
            .build()

        if (NotificationManagerCompat.from(this).areNotificationsEnabled()) {
            NotificationManagerCompat.from(this).notify(4001, notif)
        }
    }

    private fun createChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel(
                CHANNEL_ID,
                "Download Alerts",
                NotificationManager.IMPORTANCE_HIGH
            )
            getSystemService(NotificationManager::class.java)?.createNotificationChannel(ch)
        }
    }
}
