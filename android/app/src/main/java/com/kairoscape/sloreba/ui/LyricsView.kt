package com.kairoscape.sloreba.ui

import androidx.compose.animation.animateColorAsState
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.graphics.BlendMode
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.CompositingStrategy
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.library.Lyrics
import com.kairoscape.sloreba.library.Song
import kotlinx.coroutines.delay

private const val ALONE_MS = 3500L               // so long after a finger the words follow the song again

/** The words of the song, over its darkened picture. The line that is sung is bright; a tap on another goes there. */
@Composable
fun LyricsView(model: AppModel, now: Now, lyrics: Lyrics, onClose: () -> Unit, onSong: (() -> Unit)?) {
    val look = LocalLook.current
    val list = rememberLazyListState()
    var line by remember(lyrics) { mutableIntStateOf(lyrics.at(model.position())) }
    var held by remember { mutableStateOf(false) }
    LaunchedEffect(lyrics, now.id, now.playing) {
        while (lyrics.timed) {
            line = lyrics.at(model.position() + .15f)
            delay(if (now.playing) 100 else 1000)
        }
    }
    LaunchedEffect(list) {
        list.interactionSource.interactions.collect { if (it is DragInteraction.Start) held = true else if (it is DragInteraction.Stop || it is DragInteraction.Cancel) held = false }
    }
    var free by remember { mutableStateOf(false) }               // the owner looks around in it
    LaunchedEffect(held) {
        if (held) free = true
        else {
            delay(ALONE_MS)
            free = false
        }
    }
    val view = LocalView.current
    DisposableEffect(now.playing) {                              // nobody touches the phone while reading along
        view.keepScreenOn = now.playing
        onDispose { view.keepScreenOn = false }
    }
    Column(Modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(56.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(Icon.Down, "Close the lyrics", onClose, line = 28.dp)
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                Words(now.title, size = 16, align = TextAlign.Center)
                if (now.artist.isNotEmpty()) Words(now.artist, size = 14, color = look.muted, align = TextAlign.Center)
            }
            if (onSong != null) IconButton(Icon.More, "More", onSong) else Box(Modifier.padding(horizontal = 24.dp))
        }
        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth(), Alignment.TopCenter) {
            val half = maxHeight / 2
            var first by remember(lyrics) { mutableStateOf(true) }
            if (lyrics.timed) LaunchedEffect(line, free, lyrics) {
                if (free) return@LaunchedEffect
                val to = line.coerceAtLeast(0)
                val there = list.layoutInfo.visibleItemsInfo.firstOrNull { it.index == to }
                if (first || there == null) list.scrollToItem(to)
                first = false
                list.layoutInfo.visibleItemsInfo.firstOrNull { it.index == to }?.let { list.animateScrollBy(it.offset + it.size / 2f) }
            }
            LazyColumn(
                Modifier.fillMaxSize().graphicsLayer { compositingStrategy = CompositingStrategy.Offscreen }.drawWithContent {
                    drawContent()
                    drawRect(Brush.verticalGradient(0f to Color.Transparent, .16f to Color.Black, .84f to Color.Black, 1f to Color.Transparent), blendMode = BlendMode.DstIn)
                },
                list, PaddingValues(start = 20.dp, end = 20.dp, top = if (lyrics.timed) half else 72.dp, bottom = if (lyrics.timed) half else 72.dp),
                verticalArrangement = if (lyrics.timed) Arrangement.Top else Arrangement.Center,       // a few lines are in the middle
                horizontalAlignment = Alignment.CenterHorizontally,
            ) {
                itemsIndexed(lyrics.lines) { i, verse ->
                    val color by animateColorAsState(if (!lyrics.timed || i == line) look.text else look.text.copy(alpha = .45f), brisk(220), label = "line")
                    val at = verse.at
                    Words(
                        verse.text.ifEmpty { if (lyrics.timed) "♪" else " " },
                        Modifier.widthIn(max = 560.dp).fillMaxWidth().clip(RoundedCornerShape(16.dp))
                            .then(if (at == null) Modifier else Modifier.clickable(role = Role.Button, onClickLabel = "Go to this line") { model.seek(at); line = i; free = false })
                            .padding(horizontal = 12.dp, vertical = if (lyrics.timed) 10.dp else 4.dp),
                        if (lyrics.timed) 24 else 20, color, lines = 6, align = TextAlign.Center,
                    )
                }
            }
        }
        Box(Modifier.padding(top = 8.dp, bottom = 20.dp)) { PlayButton(now.playing, model::toggle, 64.dp) }
    }
}

/** Give a song its words, or take them away. */
@Composable
fun ColumnScope.LyricsSheet(song: Song, has: Boolean, onFile: () -> Unit, onPaste: () -> Unit, onRemove: () -> Unit) {
    Column(Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp, bottom = 10.dp), Arrangement.spacedBy(2.dp)) {
        Words(if (has) "Lyrics" else "Add lyrics", size = 20)
        Words(song.title, size = 14, color = LocalLook.current.muted)
    }
    Column(Modifier.padding(bottom = 12.dp)) {
        SheetRow("Choose a file", ".lrc or text", Icon.Folder, false, onClick = onFile)
        SheetRow("Paste", "what you copied", Icon.Pen, false, onClick = onPaste)
        if (has) SheetRow("Remove the lyrics", "", Icon.Bin, false, onClick = onRemove)
    }
}
