package com.kairoscape.sloreba

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsIgnoringVisibility
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import androidx.core.net.toUri
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import com.kairoscape.sloreba.library.Favourites
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.play.Trouble
import com.kairoscape.sloreba.play.Watching
import com.kairoscape.sloreba.ui.AboutSheet
import com.kairoscape.sloreba.ui.Backdrop
import com.kairoscape.sloreba.ui.LibraryScreen
import com.kairoscape.sloreba.ui.LocalLook
import com.kairoscape.sloreba.ui.Notice
import com.kairoscape.sloreba.ui.PlacesSheet
import com.kairoscape.sloreba.ui.PlayerScreen
import com.kairoscape.sloreba.ui.SettingsSheet
import com.kairoscape.sloreba.ui.Show
import com.kairoscape.sloreba.ui.Sheet
import com.kairoscape.sloreba.ui.rememberArt
import com.kairoscape.sloreba.ui.SongSheet
import com.kairoscape.sloreba.ui.SoundSheet

class MainActivity : ComponentActivity() {
    private val model: AppModel by viewModels()
    private var allowed by mutableStateOf(false)
    private val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO else Manifest.permission.READ_EXTERNAL_STORAGE
    private var askedBefore = false

    private val ask = registerForActivityResult(RequestPermission()) { yes ->
        check()
        // Turned down for good: Android doesn't ask again, only its settings help.
        if (!yes && askedBefore && !shouldShowRequestPermissionRationale(permission)) {
            try {
                startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:$packageName".toUri()))
            } catch (_: ActivityNotFoundException) {
                Trouble.now.value = "Allow music in the phone's settings, under Apps, Sloreba"
            }
        }
        askedBefore = true
    }

    private val askToShow = registerForActivityResult(RequestPermission()) {}

    /** The player on the lock screen and among the notifications needs a yes. Asked once, when music plays. */
    private fun showOutside() {
        if (Build.VERSION.SDK_INT < 33 || checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
        val asked = getPreferences(MODE_PRIVATE)
        if (asked.getBoolean("asked to show", false)) return
        asked.edit { putBoolean("asked to show", true) }
        askToShow.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    private fun check() {
        allowed = checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
        if (allowed) model.follow()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        if (savedInstanceState == null) Start.begin(this)
        super.onCreate(savedInstanceState)
        lifecycleScope.launch {
            delay(Start.WELL_MS)
            Start.well(this@MainActivity)
        }
        enableEdgeToEdge(SystemBarStyle.dark(0), SystemBarStyle.dark(0))
        check()
        setContent {
            val theme by model.taste.theme.collectAsStateWithLifecycle()
            val light by model.taste.light.collectAsStateWithLifecycle()
            LaunchedEffect(light) {
                WindowCompat.getInsetsController(window, window.decorView).run {
                    isAppearanceLightStatusBars = light
                    isAppearanceLightNavigationBars = light
                }
            }
            CompositionLocalProvider(LocalLook provides theme.look(light)) { Screen() }
        }
    }

    @OptIn(ExperimentalLayoutApi::class)
    @androidx.compose.runtime.Composable
    private fun Screen() {
        val open by model.open.collectAsStateWithLifecycle()
        val now by model.now.collectAsStateWithLifecycle()
        val songs by model.songs.collectAsStateWithLifecycle()
        val place by model.place.collectAsStateWithLifecycle()
        val hearts by Favourites.ids.collectAsStateWithLifecycle()
        val list = rememberLazyListState()
        var settings by remember { mutableStateOf(false) }
        var sound by remember { mutableStateOf(false) }
        var about by remember { mutableStateOf(false) }
        var places by remember { mutableStateOf(false) }
        var song by remember { mutableStateOf<Song?>(null) }
        var lastSong by remember { mutableStateOf<Song?>(null) }         // still shown while its sheet goes down
        song?.let { lastSong = it }
        val player = open && now != null
        val show = remember { Show() }
        val art = rememberArt(model, player)
        LaunchedEffect(now?.playing) { if (now?.playing == true) showOutside() }
        Box(Modifier.fillMaxSize()) {
            Backdrop(player, art, show)
            AnimatedContent(
                player, Modifier.windowInsetsPadding(WindowInsets.systemBarsIgnoringVisibility).imePadding(), label = "screen",
                transitionSpec = {
                    if (targetState) (slideInVertically(tween(260)) { it / 6 } + fadeIn(tween(200))) togetherWith fadeOut(tween(120))
                    else fadeIn(tween(200)) togetherWith (slideOutVertically(tween(200)) { it / 6 } + fadeOut(tween(140)))
                },
            ) { playing ->
                if (playing) PlayerScreen(model, show, art != null, sound || settings || about, { sound = true }, { settings = true })
                else LibraryScreen(model, allowed, list, { ask.launch(permission) }, { places = true }, { settings = true }, { song = it })
            }
            if (player) Notice(Modifier.windowInsetsPadding(WindowInsets.systemBarsIgnoringVisibility).padding(top = 56.dp))
            Sheet(places, { places = false }) {
                PlacesSheet(songs.orEmpty(), hearts, place) {
                    model.place.value = it
                    places = false
                    list.requestScrollToItem(0)
                }
            }
            Sheet(song != null, { song = null }) {
                lastSong?.let { s ->
                    SongSheet(s, s.id in hearts, { model.next(s); song = null }, { model.last(s); song = null }, { model.heart(s.id); song = null })
                }
            }
            Sheet(sound, { sound = false }) { SoundSheet() }
            Sheet(settings, { settings = false }) { SettingsSheet(model.taste, model::pictures) { settings = false; about = true } }
            Sheet(about, { about = false }) { AboutSheet() }
        }
    }

    override fun onStart() {
        super.onStart()
        check()                                              // it may have been allowed in the settings meanwhile
        Watching.now.value = true
        model.connect()                                      // the player may have been closed meanwhile
        model.look()                                         // there may be new pictures in the folder
    }

    override fun onStop() {
        Watching.now.value = false
        Start.well(this)
        model.leave()
        super.onStop()
    }
}
