package com.streamvault.app

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.streamvault.app.data.AppSettings
import com.streamvault.app.data.SettingsStore
import com.streamvault.app.permissions.PermissionScreen
import com.streamvault.app.permissions.PermissionState
import com.streamvault.app.permissions.Permissions
import com.streamvault.app.service.MediaListenerService
import com.streamvault.app.ui.AppUi
import com.streamvault.app.ui.DetectedMedia

class MainActivity : ComponentActivity() {

    private lateinit var store: SettingsStore
    private var permState by mutableStateOf(PermissionState(false, false, false))
    private var pendingItem by mutableStateOf<DetectedMedia?>(null)
    private var prompted = false

    private val requestPerms = registerForActivityResult(
        ActivityResultContracts.RequestMultiplePermissions()
    ) { results ->
        permState = Permissions.check(this)
        if (!permState.ready && results.values.any { !it }) {
            Permissions.closeApp(this)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        store = SettingsStore(applicationContext)
        permState = Permissions.check(this)
        readIntent(intent)

        if (!permState.ready && !prompted) {
            prompted = true
            requestPerms.launch(Permissions.runtimeList())
        }

        setContent {
            val settings by store.flow.collectAsState(initial = AppSettings())
            if (!permState.ready) {
                PermissionScreen(
                    state = permState,
                    onOpenSettings = { Permissions.openAppSettings(this) },
                    onContinue = {
                        permState = Permissions.check(this)
                        if (!permState.ready) {
                            Permissions.closeApp(this)
                        }
                    },
                    onExit = { Permissions.closeApp(this) }
                )
            } else {
                AppUi(
                    settings = settings,
                    permissions = permState,
                    store = store,
                    pendingItem = pendingItem,
                    onClearPending = { pendingItem = null },
                    onOpenNotifSettings = { Permissions.openNotifSettings(this) },
                    onOpenListenerSettings = { Permissions.openListenerSettings(this) }
                )
            }
        }
    }

    override fun onResume() {
        super.onResume()
        permState = Permissions.check(this)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        readIntent(intent)
    }

    private fun readIntent(intent: Intent?) {
        val data = intent?.data
        val url = data?.getQueryParameter("url")
            ?: intent?.getStringExtra(MediaListenerService.EXTRA_URL)
            ?: return
        val title = data?.getQueryParameter("title")
            ?: intent?.getStringExtra(MediaListenerService.EXTRA_TITLE)
            ?: ""
        val artist = data?.getQueryParameter("artist")
            ?: intent?.getStringExtra(MediaListenerService.EXTRA_ARTIST)
            ?: ""
        val source = data?.getQueryParameter("source")
            ?: intent?.getStringExtra(MediaListenerService.EXTRA_SOURCE)
            ?: "youtube"
        val isPlaylist = (data?.getQueryParameter("playlist")?.toBoolean())
            ?: intent?.getBooleanExtra(MediaListenerService.EXTRA_PLAYLIST, false)
            ?: false

        pendingItem = DetectedMedia(url, title, artist, source, isPlaylist)
    }
}
