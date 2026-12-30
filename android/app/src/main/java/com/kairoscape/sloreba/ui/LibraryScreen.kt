package com.kairoscape.sloreba.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.library.Favourites
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.play.Trouble
import kotlinx.coroutines.delay

@Composable
fun LibraryScreen(
    model: AppModel, allowed: Boolean, list: LazyListState, onAllow: () -> Unit,
    onPlaces: () -> Unit, onSettings: () -> Unit, onSong: (Song) -> Unit,
) {
    val look = LocalLook.current
    val songs by model.songs.collectAsStateWithLifecycle()
    val shown by model.shown.collectAsStateWithLifecycle()
    val place by model.place.collectAsStateWithLifecycle()
    val search by model.search.collectAsStateWithLifecycle()
    val now by model.now.collectAsStateWithLifecycle()
    val hearts by Favourites.ids.collectAsStateWithLifecycle()
    BackHandler(search != null) { model.search.value = null }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().heightIn(min = 76.dp).padding(start = 12.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            val asked = search
            if (asked != null) {
                Spacer(Modifier.width(12.dp))
                Search(asked, Modifier.weight(1f)) { model.search.value = it }
                IconButton(Icon.Close, "Stop searching", { model.search.value = null })
            } else {
                Column(
                    Modifier.weight(1f).clip(RoundedCornerShape(16.dp)).clickable(allowed, role = Role.Button, onClickLabel = "Choose a folder", onClick = onPlaces)
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Words(if (allowed) place.title else "Sloreba", Modifier.weight(1f, false), 25)
                        if (allowed) Line(Icon.Down, look.muted, 22.dp, Modifier.padding(start = 4.dp, top = 3.dp))
                    }
                    if (songs != null) Words(if (shown.size == 1) "1 song" else "${shown.size} songs", size = 14, color = look.muted)
                }
                if (allowed) IconButton(Icon.Search, "Search", { model.search.value = "" })
                IconButton(Icon.Settings, "Theme and sleep timer", onSettings)
            }
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            when {
                !allowed -> Message("Your music, slowed", "Sloreba plays the songs that are on this phone. For that it needs to see them.", "Show my songs", onAllow)
                songs == null -> Unit
                songs!!.isEmpty() -> Message("No songs yet", "Copy music to this phone, and it shows up here by itself.")
                shown.isEmpty() && search != null -> Message("Nothing found", "No song or artist here is called that.")
                shown.isEmpty() -> Message("No favourites yet", "Tap the heart of a song you love.")
                else -> LazyColumn(Modifier.fillMaxSize(), list, PaddingValues(start = 12.dp, end = 12.dp, bottom = 12.dp)) {
                    itemsIndexed(shown, key = { _, s -> s.id }, contentType = { _, _ -> 0 }) { i, song ->
                        SongRow(i + 1, song, song.id == now?.id, song.id in hearts, { model.play(shown, song) }, { onSong(song) }, { model.heart(song.id) })
                    }
                }
            }
        }
        Notice()
        now?.let { MiniPlayer(model, it) }
    }
}

@Composable
private fun Search(text: String, modifier: Modifier, onChange: (String) -> Unit) {
    val look = LocalLook.current
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    BasicTextField(
        text, onChange, modifier.focusRequester(focus).semantics { contentDescription = "Search" }, singleLine = true, textStyle = wordStyle(22, look.text),
        cursorBrush = SolidColor(look.accent), keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        decorationBox = { field ->
            Box {
                if (text.isEmpty()) Words("Song or artist", size = 22, color = look.muted)
                field()
            }
        },
    )
}

@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun SongRow(number: Int, song: Song, playing: Boolean, heart: Boolean, onPlay: () -> Unit, onMore: () -> Unit, onHeart: () -> Unit) {
    val look = LocalLook.current
    Row(
        Modifier.fillMaxWidth().heightIn(min = 62.dp).clip(RoundedCornerShape(16.dp)).background(if (playing) look.playing else Color.Transparent)
            .drawBehind { if (playing) drawRect(look.accent, androidx.compose.ui.geometry.Offset(0f, size.height * .28f), Size(3.dp.toPx(), size.height * .44f)) }
            .combinedClickable(role = Role.Button, onLongClickLabel = "More", onLongClick = onMore, onClick = onPlay).padding(start = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Words("$number", Modifier.width(if (number > 999) 44.dp else 36.dp), 15, if (playing) look.accent else look.muted)
        Column(Modifier.weight(1f).padding(end = 12.dp, top = 6.dp, bottom = 6.dp)) {
            Words(song.title, size = 17)
            if (song.under.isNotEmpty()) Words(song.under, size = 14, color = look.muted)
        }
        if (heart) IconButton(Icon.Heart, "Remove from favourites", onHeart, on = true, fills = true, line = 20.dp)
    }
}

@Composable
private fun Message(title: String, text: String, button: String? = null, onClick: () -> Unit = {}) {
    val look = LocalLook.current
    Column(Modifier.fillMaxSize().padding(horizontal = 40.dp), Arrangement.Center, Alignment.CenterHorizontally) {
        Words(title, size = 24, align = TextAlign.Center, lines = 2)
        Words(text, Modifier.padding(top = 8.dp), 16, look.muted, lines = 5, align = TextAlign.Center)
        if (button != null) {
            Box(
                Modifier.padding(top = 24.dp).heightIn(min = 52.dp).clip(RoundedCornerShape(50)).background(look.accent)
                    .clickable(role = Role.Button, onClick = onClick).padding(horizontal = 28.dp),
                Alignment.Center,
            ) { Words(button, size = 17, color = look.accentText) }
        }
    }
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
    AnimatedVisibility(text != null, modifier.fillMaxWidth(), enter = fadeIn(), exit = fadeOut()) {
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
            }.pointerInput(Unit) { detectVerticalDragGestures { _, by -> if (by < -2.dp.toPx()) model.open.value = true } }.padding(start = 16.dp, end = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Line(Icon.Up, look.muted, 22.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
            Words(now.title, size = 17)
            if (now.artist.isNotEmpty()) Words(now.artist, size = 14, color = look.muted)
        }
        Spacer(Modifier.width(8.dp))
        PlayButton(now.playing, model::toggle, 50.dp)
        SkipButton(true, { model.skip(true) }, 48.dp)
    }
}
