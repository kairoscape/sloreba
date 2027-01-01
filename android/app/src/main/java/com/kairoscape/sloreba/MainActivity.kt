package com.kairoscape.sloreba

import android.content.ActivityNotFoundException
import android.content.ClipboardManager
import android.content.ClipData
import android.content.Intent
import android.content.pm.PackageManager
import android.Manifest
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.DocumentsContract
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts.OpenDocument
import androidx.activity.result.contract.ActivityResultContracts.RequestPermission
import androidx.activity.SystemBarStyle
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.scaleIn
import androidx.compose.animation.scaleOut
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsIgnoringVisibility
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import androidx.core.net.toUri
import androidx.core.view.WindowCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.lifecycleScope
import com.kairoscape.sloreba.library.findSongs
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.Texts
import com.kairoscape.sloreba.play.Cut
import com.kairoscape.sloreba.play.Trouble
import com.kairoscape.sloreba.play.Watching
import com.kairoscape.sloreba.sound.Sound
import com.kairoscape.sloreba.ui.AboutSheet
import com.kairoscape.sloreba.ui.Backdrop
import com.kairoscape.sloreba.ui.brisk
import com.kairoscape.sloreba.ui.CutSheet
import com.kairoscape.sloreba.ui.LibraryAsks
import com.kairoscape.sloreba.ui.LibraryScreen
import com.kairoscape.sloreba.ui.ListSheet
import com.kairoscape.sloreba.ui.LocalLook
import com.kairoscape.sloreba.ui.LyricsSheet
import com.kairoscape.sloreba.ui.NameSheet
import com.kairoscape.sloreba.ui.Notice
import com.kairoscape.sloreba.ui.PickSheet
import com.kairoscape.sloreba.ui.PlacesSheet
import com.kairoscape.sloreba.ui.PlayerScreen
import com.kairoscape.sloreba.ui.QueueSheet
import com.kairoscape.sloreba.ui.rememberArt
import com.kairoscape.sloreba.ui.SettingsSheet
import com.kairoscape.sloreba.ui.Sheet
import com.kairoscape.sloreba.ui.Show
import com.kairoscape.sloreba.ui.SongAct
import com.kairoscape.sloreba.ui.SongSheet
import com.kairoscape.sloreba.ui.SortSheet
import com.kairoscape.sloreba.ui.SoundSheet
import com.kairoscape.sloreba.ui.ToListSheet
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** What lies over the screen. One at a time. */
private sealed interface Over {
    data object Places : Over
    data object Queue : Over
    data object Sound : Over
    data object NameSound : Over
    data object Settings : Over
    data object About : Over
    data object Sorting : Over
    data object CutOff : Over
    data class One(val song: Song) : Over
    data class ToList(val songs: kotlin.collections.List<Song>) : Over
    data class Name(val songs: kotlin.collections.List<Song>) : Over
    data class List(val key: Long) : Over
    data class Pick(val key: Long) : Over
    data class Rename(val key: Long) : Over
    data class Lyrics(val song: Song) : Over
}

class MainActivity : ComponentActivity() {
    private val model: AppModel by viewModels()
    private var allowed by mutableStateOf(false)
    private val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO else Manifest.permission.READ_EXTERNAL_STORAGE
    private var askedBefore = false

    private val ask = registerForActivityResult(RequestPermission()) { yes ->
        check()
        // Turned down for good: Android doesn't ask again, only its settings help.
        if (!yes && askedBefore && !shouldShowRequestPermissionRationale(permission)) {
            phoneSettings()
        }
        askedBefore = true
    }

    private val lyricsFile = registerForActivityResult(OpenDocument()) { uri ->
        val song = model.lyricsFor
        if (uri != null && song != null) lifecycleScope.launch { lyrics(song, Texts.read(this@MainActivity, uri), "There are no lyrics in this file") }
    }

    private suspend fun lyrics(song: Song, text: String?, ifNone: String) {
        show.added = true
        val kept = text != null && Texts.keep(this, song, text)
        if (!kept) show.added = false
        Trouble.now.value = if (kept) "Lyrics added" else ifNone
    }

    private fun pasted(): String? = getSystemService(ClipboardManager::class.java).primaryClip?.takeIf { it.itemCount > 0 }?.getItemAt(0)?.coerceToText(this)?.toString()

    private val show = Show()
    private val askToShow = registerForActivityResult(RequestPermission()) { yes -> if (yes) Watching.allowed.value++ }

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
        if (savedInstanceState == null) opened(intent)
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
        val hearts by Lists.hearts.collectAsStateWithLifecycle()
        val list = rememberLazyListState()
        val kept by Lists.kept.collectAsStateWithLifecycle()
        val sort by model.sort.collectAsStateWithLifecycle()
        var over by remember { mutableStateOf<Over?>(null) }
        var last by remember { mutableStateOf<Over?>(null) }             // still shown while its sheet goes down
        over?.let { last = it }
        fun close() { over = null }
        fun go(to: Place) {
            model.place.value = to
            model.search.value = null
            model.open.value = false
            list.requestScrollToItem(0)
            close()
        }
        val asks = remember {
            object : LibraryAsks {
                override fun allow() = ask.launch(permission)
                override fun places() { over = Over.Places }
                override fun settings() { over = Over.Settings }
                override fun song(song: Song) { over = Over.One(song) }
                override fun sort() { over = Over.Sorting }
                override fun list(key: Long) { over = Over.List(key) }
                override fun addTo(key: Long) { over = Over.Pick(key) }
            }
        }
        LaunchedEffect(Unit) { if (Cut.found(this@MainActivity)) over = Over.CutOff }
        val player = open && now != null
        val art = rememberArt(model, player, show)
        LaunchedEffect(now?.playing) { if (now?.playing == true) showOutside() }
        Box(Modifier.fillMaxSize()) {
            Backdrop(player, now?.playing == true, art, show)
            AnimatedContent(
                player, Modifier.windowInsetsPadding(WindowInsets.systemBarsIgnoringVisibility).imePadding(), label = "screen",
                // The new screen rises, the old one sinks back and fades behind it.
                transitionSpec = {
                    (if (targetState) (slideInVertically(brisk(280)) { it / 8 } + fadeIn(brisk(200))) togetherWith (fadeOut(brisk(150)) + scaleOut(brisk(280), .97f))
                    else (fadeIn(brisk(200)) + scaleIn(brisk(240), .97f)) togetherWith (slideOutVertically(brisk(240)) { it / 8 } + fadeOut(brisk(150)))).using(SizeTransform(clip = false))
                },
            ) { playing ->
                if (playing) PlayerScreen(model, show, over != null, { over = Over.Sound }, { over = Over.Settings }, { over = Over.Queue }, { over = Over.One(it) }, { over = Over.Lyrics(it) })
                else LibraryScreen(model, allowed, over != null, list, asks)
            }
            if (player) Notice(Modifier.windowInsetsPadding(WindowInsets.systemBarsIgnoringVisibility).padding(top = 56.dp))
            Sheet(over != null, ::close) {
                val all = songs.orEmpty()
                when (val o = last) {
                    null -> Unit
                    Over.Places -> PlacesSheet(all, kept, place, { over = Over.Name(emptyList()) }, ::go)
                    Over.Queue -> QueueSheet(model) { ids ->
                        val by = all.associateBy { it.id }
                        over = Over.Name(ids.mapNotNull(by::get))
                    }
                    Over.Sound -> SoundSheet { over = Over.NameSound }
                    Over.Settings -> SettingsSheet(model.taste, model::pictures) { over = Over.About }
                    Over.About -> AboutSheet()
                    Over.Sorting -> SortSheet(sort) {
                        model.sort(it)
                        close()
                    }
                    Over.CutOff -> CutSheet { close(); phoneSettings() }
                    is Over.One -> SongSheet(o.song, o.song.id in hearts, place is Place.List && !player) { what ->
                        when (what) {
                            SongAct.ToList -> over = Over.ToList(listOf(o.song))
                            SongAct.OutOfList -> (place as? Place.List)?.let { model.removeFrom(it.key, o.song) }
                            SongAct.Heart -> model.heart(o.song)
                            SongAct.Lyrics -> over = Over.Lyrics(o.song)
                            SongAct.Next -> model.next(o.song)
                            SongAct.Last -> model.last(o.song)
                            SongAct.Artist -> go(Place.Artist(o.song.artist))
                            SongAct.Album -> go(Place.Album(o.song.album))
                            SongAct.Share -> share(o.song)
                        }
                        if (what != SongAct.ToList && what != SongAct.Lyrics) close()
                    }
                    is Over.Lyrics -> {
                        val changed by Texts.changed.collectAsStateWithLifecycle()
                        val has by produceState(false, o.song, changed) { value = Texts.of(this@MainActivity, o.song) != null }
                        LyricsSheet(
                            o.song, has,
                            onFile = {
                                model.lyricsFor = o.song
                                close()
                                try {
                                    lyricsFile.launch(arrayOf("*/*"))       // Android doesn't know .lrc files by name
                                } catch (_: ActivityNotFoundException) {
                                    Trouble.now.value = "This phone can't choose files"
                                }
                            },
                            onPaste = {
                                close()
                                lifecycleScope.launch { lyrics(o.song, pasted(), "Copy the lyrics first, then paste them here") }
                            },
                            onRemove = {
                                close()
                                lifecycleScope.launch { Texts.remove(this@MainActivity, o.song) }
                            },
                        )
                    }
                    is Over.ToList -> ToListSheet(kept, { over = Over.Name(o.songs) }) { key ->
                        model.addTo(key, o.songs)
                        Trouble.now.value = "Added to ${kept.lists.firstOrNull { it.key == key }?.name}"
                        close()
                    }
                    is Over.List -> ListSheet(Place.List(o.key).title(kept), { over = Over.Pick(o.key) }, { over = Over.Rename(o.key) }) { model.delete(o.key); close() }
                    is Over.Pick -> PickSheet(Place.List(o.key).title(kept), all, kept.lists.firstOrNull { it.key == o.key }?.songs.orEmpty().mapTo(HashSet()) { it.id }) { song, yes ->
                        if (song == null) close()
                        else if (yes) model.addTo(o.key, listOf(song)) else model.removeFrom(o.key, song)
                    }
                    is Over.Rename -> NameSheet("Rename the playlist", Place.List(o.key).title(kept), "Rename") { model.rename(o.key, it); close() }
                    is Over.Name -> NameSheet("New playlist", "", "Create") { name ->
                        val key = model.create(name, o.songs)
                        if (o.songs.isEmpty()) {                          // made from the list of places: go there, and choose songs
                            go(Place.List(key))
                            over = Over.Pick(key)
                        } else {
                            Trouble.now.value = "“$name” is ready"
                            close()
                        }
                    }
                    Over.NameSound -> NameSheet("Name this sound", "", "Keep") { Sound.keep(this@MainActivity, it); over = Over.Sound }
                }
            }
        }
    }

    private fun phoneSettings() = try {
        startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, "package:$packageName".toUri()))
    } catch (_: ActivityNotFoundException) {
        Trouble.now.value = "Open the phone's settings, then Apps, Sloreba"
    }

    private fun share(song: Song) {
        val send = Intent(Intent.ACTION_SEND).setType(contentResolver.getType(song.uri) ?: "audio/*").putExtra(Intent.EXTRA_STREAM, song.uri)
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        send.clipData = ClipData.newRawUri(song.title, song.uri)
        try {
            startActivity(Intent.createChooser(send, song.title))
        } catch (_: RuntimeException) {                      // nothing to share with, or not allowed to hand it on
            Trouble.now.value = "This song can't be shared from here"
        }
    }

    /** A song opened from a file manager or a chat. Only what another app hands over, never a path. */
    private fun opened(intent: Intent?) {
        val file = intent?.takeIf { it.action == Intent.ACTION_VIEW }?.data ?: return
        intent.action = null                                 // once, not again when the phone is turned
        if (file.scheme != "content") return
        lifecycleScope.launch {
            val known = withContext(Dispatchers.IO) { ofThisPhone(file) }
            if (known != null) return@launch model.open(known)
            val name = withContext(Dispatchers.IO) {
                try {
                    contentResolver.query(file, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) it.getString(0) else null }
                } catch (_: RuntimeException) {              // whatever the other app does wrong
                    null
                }
            }
            model.open(file, name?.substringBeforeLast('.')?.take(200)?.ifEmpty { null } ?: "Opened song")
        }
    }

    /** The song of this phone that is behind such an address, if it is one. */
    private fun ofThisPhone(file: Uri): Song? = try {
        val at = if (file.authority == MediaStore.AUTHORITY) file else if (Build.VERSION.SDK_INT >= 29 && DocumentsContract.isDocumentUri(this, file)) MediaStore.getMediaUri(this, file) else null
        at?.lastPathSegment?.toLongOrNull()?.let { id -> findSongs(this).firstOrNull { it.id == id } }
    } catch (_: RuntimeException) {                          // not allowed to see the songs, or an address of its own kind
        null
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        opened(intent)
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
