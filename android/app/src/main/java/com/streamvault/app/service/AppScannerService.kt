package com.streamvault.app.service

import android.accessibilityservice.AccessibilityService
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import com.streamvault.app.MainActivity
import com.streamvault.app.data.SettingsStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

class AppScannerService : AccessibilityService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private var lastUrl = ""

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val pkg = event?.packageName?.toString() ?: return
        if (pkg != "com.spotify.music" &&
            pkg != "com.google.android.youtube" &&
            pkg != "com.google.android.apps.youtube.music"
        ) return

        val root = rootInActiveWindow ?: return
        val hit = findUrl(root) ?: return
        if (hit == lastUrl) return
        lastUrl = hit

        scope.launch {
            val settings = SettingsStore(applicationContext).flow.first()
            if (!settings.autoDetect) return@launch
            if (!NotificationManagerCompat.from(applicationContext).areNotificationsEnabled()) return@launch

            val source = if (pkg == "com.spotify.music") "spotify" else "youtube"
            val isPlaylist = hit.contains("playlist", ignoreCase = true) || hit.contains("list=", ignoreCase = true)

            val uri = Uri.Builder()
                .scheme("streamvault")
                .authority("confirm")
                .appendQueryParameter("url", hit)
                .appendQueryParameter("source", source)
                .appendQueryParameter("playlist", isPlaylist.toString())
                .build()

            val intent = Intent(Intent.ACTION_VIEW, uri, applicationContext, MainActivity::class.java).apply {
                flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP
            }
            val pi = PendingIntent.getActivity(
                applicationContext,
                hit.hashCode(),
                intent,
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
            )

            val notif = NotificationCompat.Builder(applicationContext, MediaListenerService.CHANNEL_ID)
                .setSmallIcon(android.R.drawable.stat_sys_download)
                .setContentTitle("Playlist detected in ${if (source == "spotify") "Spotify" else "YouTube"}")
                .setContentText("Tap to confirm download to Music/StreamVault")
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setAutoCancel(true)
                .setContentIntent(pi)
                .build()

            NotificationManagerCompat.from(applicationContext).notify(4002, notif)
        }
    }

    private fun findUrl(node: AccessibilityNodeInfo?): String? {
        if (node == null) return null
        val text = node.text?.toString().orEmpty()
        if (text.contains("open.spotify.com/") ||
            text.contains("youtube.com/playlist") ||
            text.contains("youtu.be/")
        ) {
            return text.trim()
        }
        for (i in 0 until node.childCount) {
            val childHit = findUrl(node.getChild(i))
            if (childHit != null) return childHit
        }
        return null
    }

    override fun onInterrupt() {}
}
