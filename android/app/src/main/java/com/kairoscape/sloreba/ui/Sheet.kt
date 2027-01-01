package com.kairoscape.sloreba.ui

import android.content.ActivityNotFoundException
import android.net.Uri
import android.provider.DocumentsContract
import androidx.activity.compose.BackHandler
import androidx.activity.compose.PredictiveBackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.library.Kept
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.plain
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.Place
import com.kairoscape.sloreba.play.Sleep
import com.kairoscape.sloreba.play.Widget
import com.kairoscape.sloreba.Sort
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay

/** Comes up from below; a tap beside it or "back" closes it. */
@Composable
fun Sheet(open: Boolean, onClose: () -> Unit, content: @Composable ColumnScope.() -> Unit) {
    val look = LocalLook.current
    val close by rememberUpdatedState(onClose)
    val back = remember { mutableFloatStateOf(0f) }          // how far Android's own "back" has come: the sheet goes along
    PredictiveBackHandler(open) { steps ->
        try {
            steps.collect { back.floatValue = it.progress }
            close()
        } catch (e: CancellationException) {                 // thought better of it
            back.floatValue = 0f
            throw e
        }
    }
    AnimatedVisibility(open, enter = fadeIn(brisk(160)), exit = fadeOut(brisk(160))) {
        Box(
            Modifier.fillMaxSize().background(Color.Black.copy(alpha = .5f)).pointerInput(Unit) { detectTapGestures { onClose() } }
                .semantics { contentDescription = "Close"; onClick { onClose(); true } },
        )
    }
    AnimatedVisibility(open, enter = slideInVertically(brisk(260)) { it } + fadeIn(brisk(120)), exit = slideOutVertically(brisk(200)) { it } + fadeOut(brisk(200))) {
        Box(Modifier.fillMaxSize().statusBarsPadding().imePadding(), Alignment.BottomCenter) {
            val shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
            var pulled by remember { mutableFloatStateOf(0f) }
            LaunchedEffect(open) { if (open) { pulled = 0f; back.floatValue = 0f } }
            Column(
                Modifier.graphicsLayer { translationY = pulled + back.floatValue * 72.dp.toPx() }.widthIn(max = 640.dp).fillMaxWidth().padding(top = 48.dp).clip(shape).background(look.menu).border(1.dp, look.edge, shape)
                    .pointerInput(Unit) { detectTapGestures { } }.navigationBarsPadding(),
            ) {
                Box(
                    Modifier.fillMaxWidth().pointerInput(Unit) {     // pulled down by its handle, it closes
                        detectVerticalDragGestures(
                            onDragEnd = { if (pulled > 70.dp.toPx()) close() else pulled = 0f }, onDragCancel = { pulled = 0f },
                        ) { change, by ->
                            change.consume()
                            pulled = (pulled + by).coerceAtLeast(0f)
                        }
                    }.padding(top = 10.dp, bottom = 6.dp),
                    Alignment.Center,
                ) { Box(Modifier.size(36.dp, 4.dp).background(look.off, CircleShape)) }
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
        if (more.isNotEmpty()) Words(more, Modifier.widthIn(max = 160.dp), 15, look.muted)
    }
}

private enum class Group(val title: String, val icon: Icon) { Artists("Artists", Icon.Person), Albums("Albums", Icon.Disc), Folders("Folders", Icon.Folder) }

/** Which songs to look at. Artists, albums and folders are lists of their own, one tap further. */
@Composable
fun ColumnScope.PlacesSheet(songs: List<Song>, kept: Kept, place: Place, onNew: () -> Unit, onChoose: (Place) -> Unit) {
    var group by rememberSaveable { mutableStateOf<Group?>(null) }
    BackHandler(group != null) { group = null }
    val groups = remember(songs) {
        fun <T> count(what: (Song) -> T) = songs.groupingBy(what).eachCount()
        fun named(all: Map<String, Int>, make: (String) -> Place) = all.filterKeys { it.isNotEmpty() }.map { (name, n) -> Triple(make(name), name, n) }.sortedBy { it.second.lowercase() }
        val folders = songs.associate { it.folder to it.folderName }
        mapOf(
            Group.Artists to named(count { it.artist }, Place::Artist),
            Group.Albums to named(count { it.album }, Place::Album),
            Group.Folders to count { it.folder }.map { (path, n) -> folders.getValue(path).let { Triple(Place.Folder(path, it), it, n) } }.sortedBy { it.second.lowercase() },
        )
    }
    val inside = group
    if (inside != null) {
        Row(Modifier.padding(start = 10.dp, top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(Icon.Chevron, "Back", { group = null }, Modifier.rotate(180f))
            Words(inside.title, size = 20)
        }
        LazyColumn(Modifier.padding(bottom = 12.dp)) {
            items(groups.getValue(inside)) { (to, name, n) -> SheetRow(name, "$n", inside.icon, place == to) { onChoose(to) } }
        }
        return
    }
    val here = remember(songs) { songs.mapTo(HashSet()) { it.id } }
    LazyColumn(Modifier.padding(top = 14.dp, bottom = 12.dp)) {
        item { SheetRow("All songs", "${songs.size}", Icon.Note, place == Place.All) { onChoose(Place.All) } }
        item { SheetRow("Favourites", "${kept.hearts.count { it.id in here }}", Icon.Heart, place == Place.Favourite) { onChoose(Place.Favourite) } }
        item { SheetRow("Newest", "", Icon.Clock, place == Place.Newest) { onChoose(Place.Newest) } }
        items(kept.lists, key = { it.key }) { l ->
            SheetRow(l.name, "${l.songs.count { it.id in here }}", Icon.Queue, place == Place.List(l.key)) { onChoose(Place.List(l.key)) }
        }
        item { SheetRow("New playlist", "", Icon.Plus, false, onNew) }
        for (g in Group.entries) item {
            val n = groups.getValue(g).size
            if (n > 0) SheetRow(g.title, "$n", g.icon, false) { group = g }
        }
    }
}

/** Which playlist these songs go to. */
@Composable
fun ColumnScope.ToListSheet(kept: Kept, onNew: () -> Unit, onChoose: (Long) -> Unit) {
    Words("Add to a playlist", Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp, bottom = 8.dp), 19)
    LazyColumn(Modifier.padding(bottom = 12.dp)) {
        item { SheetRow("New playlist", "", Icon.Plus, false, onNew) }
        items(kept.lists, key = { it.key }) { l -> SheetRow(l.name, "${l.songs.size}", Icon.Queue, false) { onChoose(l.key) } }
    }
}

/** What to do with a playlist. */
@Composable
fun ColumnScope.ListSheet(name: String, onAdd: () -> Unit, onRename: () -> Unit, onDelete: () -> Unit) {
    var sure by remember { mutableStateOf(false) }
    Words(name, Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp, bottom = 8.dp), 19)
    SheetRow("Add songs", "", Icon.Plus, false, onAdd)
    SheetRow("Rename", "", Icon.Pen, false, onRename)
    SheetRow(if (sure) "Tap again to delete the playlist" else "Delete", if (sure) "" else "Songs stay", Icon.Bin, sure) { if (sure) onDelete() else sure = true }
    Spacer(Modifier.height(12.dp))
}

@Composable
fun ColumnScope.SortSheet(sort: Sort, onChoose: (Sort) -> Unit) {
    Words("Sort by", Modifier.padding(start = 26.dp, top = 18.dp, bottom = 8.dp), 19)
    for (s in Sort.entries) SheetRow(s.title, "", when (s) { Sort.Name -> Icon.Note; Sort.Artist -> Icon.Person; Sort.Newest -> Icon.Up; Sort.Length -> Icon.Clock }, s == sort) { onChoose(s) }
    Spacer(Modifier.height(12.dp))
}

/** Asks for a name. */
@Composable
fun ColumnScope.NameSheet(title: String, start: String, button: String, onDone: (String) -> Unit) {
    val look = LocalLook.current
    var text by remember { mutableStateOf(TextFieldValue(start, TextRange(0, start.length))) }
    val focus = remember { FocusRequester() }
    val name = text.text.trim()
    LaunchedEffect(Unit) { focus.requestFocus() }
    Words(title, Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp), 19)
    BasicTextField(
        text, { if (it.text.length <= 60) text = it },
        Modifier.fillMaxWidth().padding(horizontal = 26.dp, vertical = 14.dp).pane(look, RoundedCornerShape(16.dp)).padding(horizontal = 16.dp, vertical = 14.dp)
            .focusRequester(focus).semantics { contentDescription = "Name" },
        singleLine = true, textStyle = wordStyle(18, look.text), cursorBrush = SolidColor(look.accent),
        keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
        keyboardActions = KeyboardActions { if (name.isNotEmpty()) onDone(name) },
    )
    BigButton(button, Modifier.align(Alignment.CenterHorizontally).padding(bottom = 18.dp).alpha(if (name.isEmpty()) .4f else 1f)) { if (name.isNotEmpty()) onDone(name) }
}

/** Every song, to tap those that belong into this playlist. No song: done. */
@Composable
fun ColumnScope.PickSheet(name: String, songs: List<Song>, inside: Set<Long>, onTap: (Song?, Boolean) -> Unit) {
    val look = LocalLook.current
    var search by remember { mutableStateOf("") }
    val found = remember(songs, search) {
        val words = plain(search).split(' ').filter { it.isNotEmpty() }
        if (words.isEmpty()) songs else songs.filter { s -> words.all { it in s.words } }
    }
    Row(Modifier.padding(start = 26.dp, end = 26.dp, top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Words("Add to $name", size = 19)
            Words(if (inside.size == 1) "1 song" else "${inside.size} songs", size = 14, color = look.muted)
        }
        Box(
            Modifier.heightIn(min = 44.dp).clip(RoundedCornerShape(50)).background(look.accent).clickable(role = Role.Button) { onTap(null, false) }.padding(horizontal = 20.dp),
            Alignment.Center,
        ) { Words("Done", color = look.accentText) }
    }
    Row(
        Modifier.fillMaxWidth().padding(horizontal = 26.dp, vertical = 12.dp).pane(look, RoundedCornerShape(16.dp)).padding(horizontal = 14.dp, vertical = 12.dp),
        Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
    ) {
        Line(Icon.Search, look.muted, 20.dp)
        SearchField(search, Modifier.weight(1f), 17, false) { search = it }
    }
    LazyColumn(Modifier.weight(1f), contentPadding = PaddingValues(bottom = 12.dp)) {
        items(found, key = { it.id }) { s ->
            val on = s.id in inside
            Row(
                Modifier.fillMaxWidth().padding(horizontal = 12.dp).heightIn(min = 58.dp).clip(RoundedCornerShape(16.dp))
                    .toggleable(on, role = Role.Checkbox) { onTap(s, it) }.padding(horizontal = 14.dp),
                Arrangement.spacedBy(14.dp), Alignment.CenterVertically,
            ) {
                Tile(s.uri, 42.dp)
                Column(Modifier.weight(1f)) {
                    Words(s.title, size = 16)
                    if (s.under.isNotEmpty()) Words(s.under, size = 14, color = look.muted)
                }
                Line(if (on) Icon.Tick else Icon.Plus, if (on) look.accent else look.muted, 22.dp)
            }
        }
    }
}

/** What is played next. Drag a song to another place, or take it out. */
@Composable
fun ColumnScope.QueueSheet(model: AppModel, onKeep: (List<Long>) -> Unit) {
    val look = LocalLook.current
    val queue by model.queued.collectAsStateWithLifecycle()
    val index by model.index.collectAsStateWithLifecycle()
    val now by model.now.collectAsStateWithLifecycle()
    DisposableEffect(Unit) { model.lookAtQueue(true); onDispose { model.lookAtQueue(false) } }
    val all = queue.orEmpty()
    val shuffled = now?.shuffle == true
    val at = all.indexOfFirst { it.at == index }
    val list = rememberLazyListState()
    var there by remember { mutableStateOf(false) }
    LaunchedEffect(all.isNotEmpty()) { if (!there && at > 0) list.scrollToItem((at - 1).coerceAtLeast(0)); if (all.isNotEmpty()) there = true }
    Row(Modifier.padding(start = 26.dp, end = 12.dp, top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Words("Up next", size = 20)
            if (at >= 0) Words(if (shuffled) "${at + 1} of ${all.size}, shuffled" else "${at + 1} of ${all.size}", size = 14, color = look.muted)
        }
        IconButton(Icon.Plus, "Keep as a playlist", { onKeep(all.map { it.id }.filter { it > 0 }) })
    }
    Reorder(all, { it.id }, list, !shuffled && all.size > 1, model::moveQueued, Modifier.weight(1f, false), PaddingValues(horizontal = 12.dp, vertical = 8.dp)) { q, _, handle ->
        val on = q.at == index
        Row(
            Modifier.fillMaxWidth().heightIn(min = 58.dp).clip(RoundedCornerShape(16.dp)).background(if (on) look.playing else Color.Transparent)
                .clickable(role = Role.Button) { model.jump(q.at) }.padding(start = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Column(Modifier.weight(1f).padding(vertical = 6.dp)) {
                Words(q.title, size = 16, color = if (on) look.accent else look.text)
                if (q.artist.isNotEmpty()) Words(q.artist, size = 14, color = look.muted)
            }
            if (!on) IconButton(Icon.Close, "Remove", { model.removeQueued(q.at) }, size = 44.dp, line = 18.dp)
            handle()
        }
    }
}

/** The phone closed the app while it played. */
@Composable
fun ColumnScope.CutSheet(onOpen: () -> Unit) {
    Words("Did the music stop by itself?", Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp), 20, lines = 2)
    Words(
        "Some phones close apps in the background to save battery. If yours does, set the battery use of Sloreba to “Unrestricted” in the phone’s settings, and it keeps playing.",
        Modifier.padding(horizontal = 26.dp, vertical = 8.dp), 16, LocalLook.current.muted, lines = 8,
    )
    BigButton("Open the settings", Modifier.align(Alignment.CenterHorizontally).padding(top = 8.dp, bottom = 20.dp), onOpen)
}

/** What to do with one song. */
@Composable
fun ColumnScope.SongSheet(song: Song, heart: Boolean, inList: Boolean, act: (SongAct) -> Unit) {
    Row(Modifier.padding(start = 26.dp, end = 26.dp, top = 18.dp, bottom = 10.dp), Arrangement.spacedBy(14.dp), Alignment.CenterVertically) {
        Tile(song.uri, 52.dp)
        Column(Modifier.weight(1f)) {
            Words(song.title, size = 19)
            if (song.under.isNotEmpty()) Words(song.under, size = 15, color = LocalLook.current.muted)
        }
    }
    Column(Modifier.weight(1f, false).verticalScroll(rememberScrollState()).padding(bottom = 12.dp)) {
        SheetRow("Add to a playlist", "", Icon.Plus, false) { act(SongAct.ToList) }
        if (inList) SheetRow("Remove from this playlist", "", Icon.Close, false) { act(SongAct.OutOfList) }
        SheetRow(if (heart) "Remove from favourites" else "Add to favourites", "", Icon.Heart, heart) { act(SongAct.Heart) }
        SheetRow("Lyrics", "", Icon.Lyrics, false) { act(SongAct.Lyrics) }
        SheetRow("Play next", "", Icon.Next, false) { act(SongAct.Next) }
        SheetRow("Play last", "", Icon.Last, false) { act(SongAct.Last) }
        if (song.artist.isNotEmpty()) SheetRow("More by ${song.artist}", "", Icon.Person, false) { act(SongAct.Artist) }
        if (song.album.isNotEmpty()) SheetRow("Album", song.album, Icon.Disc, false) { act(SongAct.Album) }
        SheetRow("Share", "", Icon.Share, false) { act(SongAct.Share) }
    }
}

enum class SongAct { ToList, OutOfList, Heart, Lyrics, Next, Last, Artist, Album, Share }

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
            Modifier.weight(1f).heightIn(min = 52.dp).pane(look, RoundedCornerShape(16.dp)).clickable(role = Role.Button, onClickLabel = "Choose a folder") {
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

/** Leads somewhere else. */
@Composable
private fun Further(text: String, onClick: () -> Unit) = Row(
    Modifier.offset(x = (-10).dp).heightIn(min = 48.dp).clip(RoundedCornerShape(14.dp)).clickable(role = Role.Button, onClick = onClick).padding(horizontal = 10.dp),
    Arrangement.spacedBy(6.dp), Alignment.CenterVertically,
) {
    Words(text, color = LocalLook.current.muted)
    Line(Icon.Chevron, LocalLook.current.muted, 18.dp)
}

/** How it looks, and when it stops. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun SettingsSheet(taste: Taste, onPictures: (Uri?) -> Unit, onAbout: () -> Unit) {
    val look = LocalLook.current
    val theme by taste.theme.collectAsStateWithLifecycle()
    val light by taste.light.collectAsStateWithLifecycle()
    val sleep by Sleep.timer.collectAsStateWithLifecycle()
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
        Row(Modifier.padding(top = 22.dp, bottom = 12.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
            Words("Sleep timer", size = 20)
            val left by produceState(Sleep.left(sleep), sleep) {
                while (sleep != null) {
                    value = Sleep.left(sleep)
                    delay(1000)
                }
                value = null
            }
            left?.let { Words("stops $it", size = 15, color = look.muted) }
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Chip("Off", sleep == null, { Sleep.timer.value = null })
            for (m in listOf(15, 30, 60)) Chip("$m min", (sleep as? Sleep.Timer.Minutes)?.minutes == m, { Sleep.timer.value = Sleep.Timer.Minutes(m) })
            Chip("End of song", sleep is Sleep.Timer.Song, { Sleep.timer.value = Sleep.Timer.Song() })
        }
        val context = LocalContext.current
        Column(Modifier.padding(top = 14.dp)) {
            if (remember { Widget.canPin(context) }) Further("Player on the home screen") { Widget.pin(context) }
            Further("About and privacy", onAbout)
        }
    }
}
