package com.streamvault.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Download
import androidx.compose.material.icons.rounded.History
import androidx.compose.material.icons.rounded.NotificationsActive
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.streamvault.app.data.AppSettings
import com.streamvault.app.data.SettingsStore
import com.streamvault.app.permissions.PermissionState
import kotlinx.coroutines.launch

data class DetectedMedia(
    val url: String,
    val title: String,
    val artist: String,
    val source: String,
    val isPlaylist: Boolean
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun AppUi(
    settings: AppSettings,
    permissions: PermissionState,
    store: SettingsStore,
    pendingItem: DetectedMedia?,
    onClearPending: () -> Unit,
    onOpenNotifSettings: () -> Unit,
    onOpenListenerSettings: () -> Unit
) {
    var tab by remember { mutableIntStateOf(0) }
    var urlText by remember { mutableStateOf("") }
    var showNotifPrompt by remember { mutableStateOf(false) }
    var history by remember { mutableStateOf(listOf<String>()) }
    val scope = rememberCoroutineScope()

    val colors = if (settings.darkTheme) darkColorScheme() else lightColorScheme()

    MaterialTheme(colorScheme = colors) {
        Scaffold(
            topBar = {
                TopAppBar(
                    title = { Text("StreamVault", fontWeight = FontWeight.Bold) }
                )
            },
            bottomBar = {
                NavigationBar {
                    NavigationBarItem(
                        selected = tab == 0,
                        onClick = { tab = 0 },
                        icon = { Icon(Icons.Rounded.Download, contentDescription = null) },
                        label = { Text("Download") }
                    )
                    NavigationBarItem(
                        selected = tab == 1,
                        onClick = { tab = 1 },
                        icon = { Icon(Icons.Rounded.History, contentDescription = null) },
                        label = { Text("History") }
                    )
                    NavigationBarItem(
                        selected = tab == 2,
                        onClick = { tab = 2 },
                        icon = { Icon(Icons.Rounded.Settings, contentDescription = null) },
                        label = { Text("Settings") }
                    )
                }
            }
        ) { padding ->
            when (tab) {
                0 -> DownloadPage(
                    modifier = Modifier.padding(padding),
                    urlText = urlText,
                    onUrlChange = { urlText = it },
                    settings = settings,
                    onModeChange = { m -> scope.launch { store.setMode(m) } },
                    onDownload = { label ->
                        history = listOf("/storage/emulated/0/${settings.musicDir}/$label.mp3") + history
                    }
                )
                1 -> HistoryPage(
                    modifier = Modifier.padding(padding),
                    items = history
                )
                2 -> SettingsPage(
                    modifier = Modifier.padding(padding),
                    settings = settings,
                    permissions = permissions,
                    onToggleTheme = { dark -> scope.launch { store.setDarkTheme(dark) } },
                    onToggleAutoDetect = { checked ->
                        scope.launch {
                            val ok = store.setAutoDetect(checked)
                            if (!ok) showNotifPrompt = true
                        }
                    },
                    onOpenListenerSettings = onOpenListenerSettings
                )
            }
        }

        if (pendingItem != null) {
            ConfirmSheet(
                item = pendingItem,
                musicDir = settings.musicDir,
                onDismiss = onClearPending,
                onConfirm = {
                    val name = pendingItem.title.ifBlank { "Track" }
                    history = listOf("/storage/emulated/0/${settings.musicDir}/$name.mp3") + history
                    urlText = pendingItem.url
                    onClearPending()
                }
            )
        }

        if (showNotifPrompt) {
            AlertDialog(
                onDismissRequest = { showNotifPrompt = false },
                icon = { Icon(Icons.Rounded.NotificationsActive, contentDescription = null) },
                title = { Text("Notifications Required") },
                text = {
                    Text("Turn on notifications in Settings to enable Auto-Detector.")
                },
                confirmButton = {
                    Button(onClick = {
                        showNotifPrompt = false
                        onOpenNotifSettings()
                    }) {
                        Text("Open Settings")
                    }
                },
                dismissButton = {
                    TextButton(onClick = { showNotifPrompt = false }) {
                        Text("Cancel")
                    }
                }
            )
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DownloadPage(
    modifier: Modifier,
    urlText: String,
    onUrlChange: (String) -> Unit,
    settings: AppSettings,
    onModeChange: (String) -> Unit,
    onDownload: (String) -> Unit
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(16.dp)
    ) {
        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
            modifier = Modifier.fillMaxWidth()
        ) {
            Column(modifier = Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("Media URL", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                OutlinedTextField(
                    value = urlText,
                    onValueChange = onUrlChange,
                    placeholder = { Text("Paste Spotify or YouTube link") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )
                SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                    SegmentedButton(
                        selected = settings.mode == "audio",
                        onClick = { onModeChange("audio") },
                        shape = MaterialTheme.shapes.small
                    ) {
                        Text("Audio (MP3)")
                    }
                    SegmentedButton(
                        selected = settings.mode == "video",
                        onClick = { onModeChange("video") },
                        shape = MaterialTheme.shapes.small
                    ) {
                        Text("Video (MP4)")
                    }
                }
                Text(
                    text = "Save to: ${settings.musicDir}",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Button(
                    onClick = { onDownload("StreamVault_Track") },
                    enabled = urlText.isNotBlank(),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp)
                ) {
                    Text("Download to Music Folder")
                }
            }
        }
    }
}

@Composable
private fun HistoryPage(modifier: Modifier, items: List<String>) {
    LazyColumn(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        if (items.isEmpty()) {
            item {
                Text(
                    text = "No downloads yet. Files save to Music/StreamVault.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        } else {
            items(items) { path ->
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = path,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(14.dp)
                    )
                }
            }
        }
    }
}

@Composable
private fun SettingsPage(
    modifier: Modifier,
    settings: AppSettings,
    permissions: PermissionState,
    onToggleTheme: (Boolean) -> Unit,
    onToggleAutoDetect: (Boolean) -> Unit,
    onOpenListenerSettings: () -> Unit
) {
    Column(
        modifier = modifier
            .fillMaxSize()
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(14.dp)
    ) {
        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Auto-Detector", fontWeight = FontWeight.SemiBold)
                    Text(
                        text = if (permissions.notifications) {
                            "Detects YouTube & Spotify songs and playlists."
                        } else {
                            "Turn on notifications to enable Auto-Detector."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Switch(
                    checked = settings.autoDetect,
                    onCheckedChange = onToggleAutoDetect
                )
            }
        }

        OutlinedButton(
            onClick = onOpenListenerSettings,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(
                if (permissions.listener) "Notification Access: Allowed" else "Allow Notification Access"
            )
        }

        Card(
            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh),
            modifier = Modifier.fillMaxWidth()
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(16.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("Dark Theme", fontWeight = FontWeight.SemiBold)
                }
                Switch(
                    checked = settings.darkTheme,
                    onCheckedChange = onToggleTheme
                )
            }
        }
    }
}

@Composable
private fun ConfirmSheet(
    item: DetectedMedia,
    musicDir: String,
    onDismiss: () -> Unit,
    onConfirm: () -> Unit
) {
    var includeAll by remember { mutableStateOf(item.isPlaylist) }
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text("Confirm Download") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(item.title.ifBlank { item.url }, fontWeight = FontWeight.SemiBold)
                if (item.artist.isNotBlank()) {
                    Text(item.artist, style = MaterialTheme.typography.bodySmall)
                }
                Text(
                    text = "Save to: /storage/emulated/0/$musicDir",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.primary
                )
                if (item.isPlaylist) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Checkbox(checked = includeAll, onCheckedChange = { includeAll = it })
                        Text("Download playlist tracks")
                    }
                }
            }
        },
        confirmButton = {
            Button(onClick = onConfirm) {
                Text("Download")
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("Cancel")
            }
        }
    )
}
