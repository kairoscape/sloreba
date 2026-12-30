package com.kairoscape.sloreba.ui

import android.content.ActivityNotFoundException
import android.net.Uri
import android.provider.DocumentsContract
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kairoscape.sloreba.Place
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.play.Sleep

/** Comes up from below; a tap beside it or "back" closes it. */
@Composable
fun Sheet(open: Boolean, onClose: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val look = LocalLook.current
    BackHandler(open, onClose)
    AnimatedVisibility(open, enter = fadeIn(tween(160)), exit = fadeOut(tween(160))) {
        Box(
            Modifier.fillMaxSize().background(Color.Black.copy(alpha = .5f)).pointerInput(Unit) { detectTapGestures { onClose() } }
                .semantics { contentDescription = "Close"; onClick { onClose(); true } },
        )
    }
    AnimatedVisibility(open, enter = slideInVertically(tween(240)) { it }, exit = slideOutVertically(tween(180)) { it }) {
        Box(Modifier.fillMaxSize().statusBarsPadding(), Alignment.BottomCenter) {
            val shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
            Column(
                Modifier.fillMaxWidth().padding(top = 48.dp).clip(shape).background(look.menu).border(1.dp, look.edge, shape)
                    .pointerInput(Unit) { detectTapGestures { } }.navigationBarsPadding().padding(top = 10.dp),
            ) {
                Box(Modifier.align(Alignment.CenterHorizontally).size(36.dp, 4.dp).background(look.off, CircleShape))
                content()
            }
        }
    }
}

@Composable
fun SheetRow(text: String, more: String, icon: Icon, on: Boolean, onClick: () -> Unit) {
    val look = LocalLook.current
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 12.dp).heightIn(min = 56.dp).clip(RoundedCornerShape(16.dp))
            .background(if (on) look.playing else Color.Transparent).clickable(role = Role.Button, onClick = onClick).padding(horizontal = 14.dp),
        Arrangement.spacedBy(16.dp), Alignment.CenterVertically,
    ) {
        Line(icon, if (on) look.accent else look.muted, 22.dp, full = on && icon == Icon.Heart)
        Words(text, Modifier.weight(1f), 17)
        if (more.isNotEmpty()) Words(more, size = 15, color = look.muted)
    }
}

/** Which songs to look at. */
@Composable
fun PlacesSheet(songs: List<Song>, hearts: Set<Long>, place: Place, onChoose: (Place) -> Unit) {
    val folders = songs.groupBy { it.folder }.map { (path, inside) -> Place.Folder(path, inside.first().folderName) to inside.size }.sortedBy { it.first.name.lowercase() }
    LazyColumn(Modifier.padding(top = 14.dp, bottom = 12.dp)) {
        item { SheetRow("All songs", "${songs.size}", Icon.Note, place == Place.All) { onChoose(Place.All) } }
        item { SheetRow("Favourites", "${songs.count { it.id in hearts }}", Icon.Heart, place == Place.Favourite) { onChoose(Place.Favourite) } }
        item { SheetRow("Newest", "", Icon.Clock, place == Place.Newest) { onChoose(Place.Newest) } }
        items(folders, key = { it.first.path }) { (folder, count) -> SheetRow(folder.name, "$count", Icon.Folder, place == folder) { onChoose(folder) } }
    }
}

/** What to do with one song. */
@Composable
fun ColumnScope.SongSheet(song: Song, heart: Boolean, onNext: () -> Unit, onLast: () -> Unit, onHeart: () -> Unit) {
    Words(song.title, Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp), 19)
    if (song.under.isNotEmpty()) Words(song.under, Modifier.padding(horizontal = 26.dp, vertical = 2.dp), 15, LocalLook.current.muted)
    Spacer(Modifier.height(10.dp))
    SheetRow("Play next", "", Icon.Next, false, onNext)
    SheetRow("Play last", "", Icon.Last, false, onLast)
    SheetRow(if (heart) "Remove from favourites" else "Add to favourites", "", Icon.Heart, heart, onHeart)
    Spacer(Modifier.height(12.dp))
}

/** Where the file picker starts: Android gives out no storage as a whole. */
private val PICTURES = DocumentsContract.buildDocumentUri("com.android.externalstorage.documents", "primary:Pictures")

/** Where pictures for songs without a cover come from. */
@Composable
private fun PicturesPart(onChoose: (Uri?) -> Unit) {
    val look = LocalLook.current
    val context = LocalContext.current
    val folder by Pictures.folder.collectAsStateWithLifecycle()
    val change by Pictures.change.collectAsStateWithLifecycle()
    var missing by remember { mutableStateOf(false) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocumentTree()) { if (it != null) onChoose(it) }
    Words("Pictures", Modifier.padding(top = 22.dp), 20)
    Words("Shown for songs without a cover", Modifier.padding(top = 2.dp, bottom = 10.dp), 15, look.muted)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Row(
            Modifier.weight(1f).heightIn(min = 52.dp).clip(RoundedCornerShape(16.dp)).background(look.surface).clickable(role = Role.Button, onClickLabel = "Choose a folder") {
                try {
                    ask.launch(folder?.tree ?: PICTURES)
                } catch (_: ActivityNotFoundException) {         // a phone without a file picker
                    missing = true
                }
            }.padding(horizontal = 16.dp),
            Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
        ) {
            Line(Icon.Folder, if (folder != null) look.accent else look.muted, 22.dp)
            Words(folder?.let { it.name.ifEmpty { "Your folder" } } ?: "Choose a folder", Modifier.weight(1f), 16)
            val count = folder?.all?.size
            if (count != null) Words(if (count == 0) "No pictures" else "$count", size = 15, color = look.muted)
        }
        if (folder != null) IconButton(Icon.Close, "Use no pictures", { onChoose(null) })
    }
    if (missing) Words("This phone has no app to choose a folder with.", Modifier.padding(top = 8.dp), 15, look.muted, lines = 2)
    if (folder != null) Box(Modifier.padding(top = 6.dp)) { SwitchRow("Change while playing", change) { Pictures.change(context, it) } }
}

/** In place of a plain dot, for the themes that move: what moves in them. On a square of 24 by 24. */
private val MOVES = mapOf(
    "rain" to listOf(6f to 5f, 13f to 9f, 19f to 4f, 9f to 15f, 17f to 16f),
    "snow" to listOf(6f to 6f, 14f to 4f, 19f to 10f, 9f to 13f, 16f to 18f, 5f to 19f),
    "stars" to listOf(5f to 8f, 11f to 4f, 18f to 7f, 14f to 13f, 6f to 17f, 19f to 18f),
    "fireflies" to listOf(6f to 9f, 14f to 5f, 18f to 13f, 10f to 17f),
)

@Composable
private fun Falling(scene: String, look: Look) = Canvas(Modifier.size(26.dp)) {
    val k = size.width / 24
    MOVES[scene].orEmpty().forEachIndexed { i, (x, y) ->
        val at = Offset(x * k, y * k)
        when (scene) {
            "rain" -> drawLine(look.accent, at - Offset(0f, 2.6f * k), at + Offset(0f, 2.6f * k), 1.6f * k, StrokeCap.Round)
            "snow" -> drawCircle(look.accent, (if (i % 2 == 0) 1.9f else 1.3f) * k, at)
            "stars" -> drawCircle(look.accent, (if (i % 3 == 1) 1.6f else .9f) * k, at)
            else -> {
                drawCircle(look.accent.copy(alpha = .3f), 3.2f * k, at)
                drawCircle(look.accent, 1.4f * k, at)
            }
        }
    }
}

/** How it looks, and when it stops. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SettingsSheet(taste: Taste, onPictures: (Uri?) -> Unit, onAbout: () -> Unit) {
    val look = LocalLook.current
    val theme by taste.theme.collectAsStateWithLifecycle()
    val light by taste.light.collectAsStateWithLifecycle()
    val sleep by Sleep.minutes.collectAsStateWithLifecycle()
    Column(Modifier.verticalScroll(rememberScrollState()).padding(start = 22.dp, end = 22.dp, top = 12.dp, bottom = 22.dp)) {
        Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            Words("Theme", size = 20)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Chip("Dark", !light, { taste.light(false) })
                Chip("Light", light, { taste.light(true) })
            }
        }
        for (row in taste.themes.chunked(5)) {
            Row(Modifier.fillMaxWidth().padding(top = 8.dp)) {
                for (t in row) {
                    val l = t.look(light)
                    Column(
                        Modifier.weight(1f).clip(RoundedCornerShape(16.dp)).selectable(t.id == theme.id, role = Role.RadioButton) { taste.choose(t) }.padding(vertical = 6.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                    ) {
                        Box(
                            Modifier.size(50.dp).border(2.dp, if (t.id == theme.id) look.accent else Color.Transparent, CircleShape).padding(5.dp)
                                .clip(CircleShape).background(Brush.linearGradient(listOf(l.canvasTop, l.canvasLow))).border(1.dp, look.line, CircleShape),
                            Alignment.Center,
                        ) { if (t.scene == null) Box(Modifier.size(20.dp).background(Brush.linearGradient(listOf(l.accentFar, l.accent)), CircleShape)) else Falling(t.scene, l) }
                        Words(t.name, Modifier.padding(top = 4.dp), 13, if (t.id == theme.id) look.text else look.muted, align = TextAlign.Center)
                    }
                }
            }
        }
        PicturesPart(onPictures)
        Words("Sleep timer", Modifier.padding(top = 22.dp, bottom = 12.dp), 20)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            for (m in listOf(0, 15, 30, 60)) Chip(if (m == 0) "Off" else "$m min", sleep == m, { Sleep.minutes.value = m })
        }
        Row(
            Modifier.padding(top = 14.dp).offset(x = (-10).dp).heightIn(min = 48.dp).clip(RoundedCornerShape(14.dp)).clickable(role = Role.Button, onClick = onAbout).padding(horizontal = 10.dp),
            Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
        ) {
            Words("About and privacy", color = look.muted)
            Line(Icon.Chevron, look.muted, 18.dp)
        }
    }
}
