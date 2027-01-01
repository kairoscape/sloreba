package com.kairoscape.sloreba.ui

import android.content.ContentUris
import android.provider.MediaStore
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.SideEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.library.plain
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.Place
import com.kairoscape.sloreba.play.Trouble
import com.kairoscape.sloreba.Sort
import kotlinx.coroutines.delay

/** What can be asked for from the list of songs; the sheets are over everything, so they are elsewhere. */
interface LibraryAsks {
    fun allow()
    fun places()
    fun settings()
    fun song(song: Song)
    fun sort()
    fun list(key: Long)
    fun addTo(key: Long)
}

@Composable
fun LibraryScreen(model: AppModel, allowed: Boolean, covered: Boolean, list: LazyListState, asks: LibraryAsks) {
    val look = LocalLook.current
    val songs by model.songs.collectAsStateWithLifecycle()
    val seen by model.shown.collectAsStateWithLifecycle()
    val shown = seen.songs
    val place by model.place.collectAsStateWithLifecycle()
    val search by model.search.collectAsStateWithLifecycle()
    val found = rememberLazyListState()                      // what is searched for has a place of its own; the list stays where it was
    val rows = if (seen.found) found else list               // by what is shown: after the last letter is gone, the results stay for a moment
    // Another order or another word: from the top. Without this the list follows the song that was the first one.
    val before = remember { arrayOfNulls<Any>(2) }
    SideEffect {
        val which = if (seen.found) 0 else 1
        if (before[which] != null && before[which] != seen.what) rows.requestScrollToItem(0)
        before[which] = seen.what
    }
    val now by model.now.collectAsStateWithLifecycle()
    val kept by Lists.kept.collectAsStateWithLifecycle()
    val hearts by Lists.hearts.collectAsStateWithLifecycle()
    val sort by model.sort.collectAsStateWithLifecycle()
    BackHandler(!covered && place != Place.All && search == null) { model.place.value = Place.All }
    BackHandler(!covered && search != null) { model.search.value = null }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 76.dp).padding(start = 12.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            val asked = search
            if (asked != null) {
                Spacer(Modifier.width(12.dp))
                SearchField(asked, Modifier.weight(1f), 22, true) { model.search.value = it }
                IconButton(Icon.Close, "Stop searching", { model.search.value = null })
            } else {
                Column(
                    Modifier.weight(1f).clip(RoundedCornerShape(16.dp)).clickable(allowed, role = Role.Button, onClickLabel = "Playlists, artists, albums and folders", onClick = asks::places)
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Words(if (allowed) place.title(kept) else "Sloreba", Modifier.weight(1f, false), 25)
                        if (allowed) Line(Icon.Down, look.muted, 22.dp, Modifier.padding(start = 4.dp, top = 3.dp))
                    }
                    if (songs != null && (shown.isNotEmpty() || place != Place.All || search != null)) Words(if (shown.size == 1) "1 song" else "${shown.size} songs", size = 14, color = look.muted)
                }
                if (allowed) IconButton(Icon.Search, "Search", { model.search.value = "" })
                IconButton(Icon.Settings, "Theme and sleep timer", asks::settings)
            }
        }
        val mine = (place as? Place.List)?.key
        if (allowed && search == null && shown.isNotEmpty()) Row(
            Modifier.fillMaxWidth().padding(start = 24.dp, end = 8.dp, bottom = 6.dp).heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically,
        ) {
            Row(
                Modifier.heightIn(min = 40.dp).pane(look, RoundedCornerShape(50)).clickable(role = Role.Button) { model.shuffled(shown) }.padding(horizontal = 16.dp),
                Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
            ) {
                Line(Icon.Shuffle, look.accent, 18.dp)
                Words("Shuffle", size = 15)
            }
            Spacer(Modifier.weight(1f))
            if (mine != null) IconButton(Icon.More, "Change the playlist", { asks.list(mine) })
            else if (place !is Place.Album && place != Place.Newest) Row(
                Modifier.heightIn(min = 44.dp).clip(RoundedCornerShape(14.dp)).clickable(role = Role.Button, onClickLabel = "Sort", onClick = asks::sort).padding(horizontal = 12.dp),
                Arrangement.spacedBy(4.dp), Alignment.CenterVertically,
            ) {
                Words(sort.title, size = 15, color = look.muted)
                Line(Icon.Down, look.muted, 16.dp)
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                !allowed -> Message(
                    "Some moments need a slower song", "Sloreba plays the songs on this phone, slowed. For that it needs to see them.", "Show my songs", true, asks::allow,
                )
                songs == null -> Unit
                shown.isEmpty() && songs!!.isNotEmpty() && place == Place.All && search == null -> Unit          // still being put in order
                songs!!.isEmpty() -> Message("No songs yet", "Copy music to this phone, and it shows up here by itself.", snail = true)
                shown.isEmpty() && search != null -> Message("Nothing found", "No song or artist here is called that.")
                shown.isEmpty() && mine != null -> Message("Nothing in it yet", "Choose the songs for this playlist.", "Add songs") { asks.addTo(mine) }
                shown.isEmpty() && place == Place.Favourite -> Message("No favourites yet", "Tap the heart of a song you love.")
                shown.isEmpty() -> Message("Nothing here", "These songs are not on the phone any more.")
                mine != null && search == null -> Arriving(place) {
                    Reorder(shown, { it.id }, list, true, { from, to -> model.moveIn(mine, shown[from], shown[to]) }, Modifier.fillMaxSize(), PaddingValues(start = 12.dp, end = 4.dp, bottom = 12.dp)) { song, _, handle ->
                        SongRow(song, song.id == now?.id, song.id in hearts, { model.play(shown, song) }, { asks.song(song) }, handle)
                    }
                }
                else -> Arriving(place) {
                    // Each with rows of its own: with the same ones, closing the search would take the list along.
                    key(rows) { CompositionLocalProvider(LocalMoving provides { rows.isScrollInProgress }) { LazyColumn(Modifier.fillMaxSize(), rows, PaddingValues(start = 12.dp, end = 4.dp, bottom = 12.dp), verticalArrangement = Arrangement.Center) {
                        items(shown, key = { it.id }, contentType = { 0 }) { song ->
                            SongRow(song, song.id == now?.id, song.id in hearts, { model.play(shown, song) }, { asks.song(song) })
                        }
                    } } }
                    Rail(rows, shown.size) { i -> letter(shown.getOrNull(i), if (place == Place.Newest) Sort.Newest else sort) }
                }
            }
        }
        Notice()
        now?.let { MiniPlayer(model, it) }
    }
}

/** What the fast scroller shows for this song. */
private fun letter(song: Song?, sort: Sort): String = when {
    song == null || sort == Sort.Newest -> "•"
    sort == Sort.Length -> "${(song.seconds / 60).toInt()} m"
    else -> plain(if (sort == Sort.Artist) song.artist else song.title).firstOrNull()?.uppercase() ?: "–"
}

@Composable
fun SearchField(text: String, modifier: Modifier, size: Int, at: Boolean, onChange: (String) -> Unit) {
    val look = LocalLook.current
    val focus = remember { FocusRequester() }
    if (at) LaunchedEffect(Unit) { focus.requestFocus() }
    BasicTextField(
        text, onChange, modifier.focusRequester(focus).semantics { contentDescription = "Search" }, singleLine = true, textStyle = wordStyle(size, look.text),
        cursorBrush = SolidColor(look.accent), keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        decorationBox = { field ->
            Box {
                if (text.isEmpty()) Words("Song or artist", size = size, color = look.muted)
                field()
            }
        },
    )
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SongRow(song: Song, playing: Boolean, heart: Boolean, onPlay: () -> Unit, onMore: () -> Unit, handle: (@Composable () -> Unit)? = null) {
    val look = LocalLook.current
    Row(
        Modifier.fillMaxWidth().heightIn(min = 64.dp).clip(RoundedCornerShape(16.dp))
            .then(if (!playing) Modifier else if (look.plain) Modifier.border(1.dp, look.chipOnEdge, RoundedCornerShape(16.dp)) else Modifier.background(look.playing))
            .combinedClickable(role = Role.Button, onLongClickLabel = "More", onLongClick = onMore, onClick = onPlay).padding(start = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Tile(song.uri, 46.dp)
        Column(Modifier.weight(1f).padding(start = 14.dp, end = 8.dp, top = 6.dp, bottom = 6.dp)) {
            Words(song.title, size = 17, color = if (playing) look.accent else look.text)
            if (song.under.isNotEmpty()) Words(song.under, size = 14, color = look.muted)
        }
        if (heart) Line(Icon.Heart, look.accent, 16.dp, full = true)
        IconButton(Icon.More, "More", onMore, size = 44.dp, line = 20.dp)
        handle?.invoke()
    }
}

@Composable
private fun Message(title: String, text: String, button: String? = null, snail: Boolean = false, onClick: () -> Unit = {}) {
    val look = LocalLook.current
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 40.dp), Arrangement.Center, Alignment.CenterHorizontally) {
        if (snail) Snail(Modifier.padding(bottom = 32.dp).size(150.dp, 116.dp))
        Words(title, size = 24, align = TextAlign.Center, lines = 3)
        Words(text, Modifier.padding(top = 8.dp), 16, look.muted, lines = 5, align = TextAlign.Center)
        if (button != null) BigButton(button, Modifier.padding(top = 24.dp), onClick)
    }
}

/** The one thing to do. */
@Composable
fun BigButton(text: String, modifier: Modifier = Modifier, onClick: () -> Unit) {
    val look = LocalLook.current
    Box(
        modifier.heightIn(min = 52.dp).clip(RoundedCornerShape(50)).background(look.accent).clickable(role = Role.Button, onClick = onClick).padding(horizontal = 28.dp),
        Alignment.Center,
    ) { Words(text, size = 17, color = look.accentText) }
}

/** What went wrong, for a moment. */
@Composable
fun Notice(modifier: Modifier = Modifier) {
    val look = LocalLook.current
    val text by Trouble.now.collectAsStateWithLifecycle()
    var last by remember { mutableStateOf("") }              // still shown while it goes away
    text?.let { last = it }
    LaunchedEffect(text) {
        if (text != null) {
            delay(5000)
            Trouble.now.value = null
        }
    }
    AnimatedVisibility(text != null, modifier.fillMaxWidth(), enter = fadeIn(brisk(160)), exit = fadeOut(brisk(220))) {
        Box(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 10.dp), Alignment.Center) {
            Words(
                last, Modifier.clip(RoundedCornerShape(16.dp)).background(look.menu).semantics { liveRegion = LiveRegionMode.Polite }
                    .padding(horizontal = 18.dp, vertical = 12.dp),
                15, lines = 3, align = TextAlign.Center,
            )
        }
    }
}

@Composable
private fun MiniPlayer(model: AppModel, now: Now) {
    val look = LocalLook.current
    var part by remember(now.id) { mutableFloatStateOf(0f) }
    LaunchedEffect(now.id, now.playing, now.seconds) {
        while (true) {
            part = if (now.seconds > 0) model.position() / now.seconds else 0f
            if (!now.playing) break
            delay(1000)
        }
    }
    Row(
        Modifier.fillMaxWidth().heightIn(min = 70.dp)
            .clickable(role = Role.Button, onClickLabel = "Open the player") { model.open.value = true }
            .drawBehind {
                val thin = 2.dp.toPx()                       // the edge to the list shows how far the song is
                drawRect(look.groove, size = Size(size.width, thin))
                drawRect(look.accent, size = Size(size.width * part.coerceIn(0f, 1f), thin))
            }.wipes {
                when (it) {
                    Way.Up -> model.open.value = true
                    Way.Left -> model.skip(true)
                    Way.Right -> model.skip(false)
                    Way.Down -> return@wipes false
                }
                true
            }.padding(start = 14.dp, end = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Tile(remember(now.id) { if (now.id > 0) ContentUris.withAppendedId(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, now.id) else null }, 44.dp)
        Spacer(Modifier.width(12.dp))
        Echoing(now.id, Modifier.weight(1f).clipToBounds()) {
            Column(Modifier.padding(vertical = 8.dp)) {
                Words(now.title, size = 17)
                if (now.artist.isNotEmpty()) Words(now.artist, size = 14, color = look.muted)
            }
        }
        Spacer(Modifier.width(8.dp))
        Rings(now.playing, look.accent, 50.dp) { PlayButton(now.playing, model::toggle, 50.dp) }
        SkipButton(true, { model.skip(true) }, 48.dp)
    }
}
