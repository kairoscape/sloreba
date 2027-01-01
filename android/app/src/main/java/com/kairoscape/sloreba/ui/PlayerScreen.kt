package com.kairoscape.sloreba.ui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableFloatState
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.boundsInRoot
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalAccessibilityManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.media3.common.Player
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.library.Lyrics
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.Texts
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.play.Sleep
import com.kairoscape.sloreba.sound.Engine
import com.kairoscape.sloreba.sound.MOST_BASS_DB
import com.kairoscape.sloreba.sound.PRESETS
import com.kairoscape.sloreba.sound.Sound
import kotlinx.coroutines.delay
import kotlin.math.roundToInt

private val EDGE = 24.dp                          // left and right of everything
private val REST = 268.dp                        // what everything but the picture needs
private const val QUIET_MS = 6000L               // so long after the last touch the controls step away

/**
 * The song that plays, in the middle of the screen: a ring to look through at its picture, which the background draws
 * (see Art.kt). While nobody touches it, only the song is there; a tap brings the controls back. covered: something
 * else lies over it.
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun PlayerScreen(model: AppModel, show: Show, covered: Boolean, onSound: () -> Unit, onSettings: () -> Unit, onQueue: () -> Unit, onSong: (Song) -> Unit, onLyrics: (Song) -> Unit) {
    val now by model.now.collectAsStateWithLifecycle()
    val at = now ?: return
    val songs by model.songs.collectAsStateWithLifecycle()
    val song: Song? = remember(songs, at.id) { songs?.firstOrNull { it.id == at.id } }
    val wave by produceState<FloatArray?>(null, song) {
        value = null
        value = song?.let { model.waves.of(it) }
    }
    val part = remember(at.id) { mutableFloatStateOf(if (at.seconds > 0) model.position() / at.seconds else 0f) }
    LaunchedEffect(at.id, at.playing, at.seconds, show.quiet) {
        while (true) {
            if (at.seconds > 0) part.floatValue = (model.position() / at.seconds).coerceIn(0f, 1f)
            delay(if (!at.playing) 1000 else if (show.quiet) 500 else 250)          // the needle moves by less than a pixel in that time
        }
    }

    val context = LocalContext.current
    val changed by Texts.changed.collectAsStateWithLifecycle()
    var lyrics by remember { mutableStateOf<Lyrics?>(null) }     // those of the last song stay until the next ones are there
    var wanted by remember { mutableStateOf(show.reading) }      // they come back with the next song that has some
    LaunchedEffect(song, changed) {
        val before = lyrics
        lyrics = song?.let { Texts.of(context, it) }
        if (before == null && lyrics != null && show.added) wanted = true
        show.added = false
    }
    val words = lyrics?.takeIf { wanted }
    show.reading = words != null
    BackHandler(!covered) { if (words != null) wanted = false else model.open.value = false }

    val quiet = show.quiet
    DisposableEffect(Unit) {
        onDispose {
            show.quiet = false
            show.reading = false
        }
    }
    var touched by remember { mutableStateOf(false) }
    val help = LocalAccessibilityManager.current                // who needs longer gets longer, a screen reader for ever
    LaunchedEffect(quiet, touched, covered, at.playing, words != null) {
        if (!at.playing || words != null) show.quiet = false
        if (quiet || touched || covered || !at.playing || words != null) return@LaunchedEffect
        delay(help?.calculateRecommendedTimeoutMillis(QUIET_MS, containsIcons = true, containsText = true, containsControls = true) ?: QUIET_MS)
        show.quiet = true
    }
    HideStatusBar(quiet)

    SharedTransitionLayout(
        Modifier.fillMaxSize().wipes {
            when (it) {
                Way.Left -> model.skip(true)
                Way.Right -> model.skip(false)
                Way.Down -> model.open.value = false
                Way.Up -> onQueue()
            }
            true
        }.pointerInput(Unit) {
            awaitEachGesture {
                awaitFirstDown(false, PointerEventPass.Initial)
                touched = true
                try {
                    while (awaitPointerEvent(PointerEventPass.Initial).changes.any { it.pressed }) Unit
                } finally {
                    touched = false
                }
            }
        },
    ) {
        AnimatedContent(
            if (words != null) Face.Words else if (quiet) Face.Song else Face.Controls, label = "face",
            transitionSpec = { if (targetState == Face.Song) fadeIn(brisk(460)) togetherWith fadeOut(brisk(300)) else fadeIn(brisk(180)) togetherWith fadeOut(brisk(120)) },
        ) { face ->
            val stage = Stage(this@SharedTransitionLayout, this, if (quiet) 460 else 240)
            if (face == Face.Words) {
                // While they fade away they may already be gone.
                val last = remember { mutableStateOf(words) }.apply { if (words != null) value = words }
                last.value?.let { LyricsView(model, at, it, { wanted = false }, song?.let { s -> { onSong(s) } }) }
            } else if (face == Face.Song) SongAlone(stage, show, at, wave, { part.floatValue }) { show.quiet = false }
            else Controls(stage, show, model, at, wave, part, onSound, onSettings, onQueue, song?.let { s -> { onSong(s) } }, song?.let { s -> { if (lyrics != null) wanted = true else onLyrics(s) } })
        }
    }
}

private enum class Face { Controls, Song, Words }

/** The status bar goes with the controls. Android's own buttons stay: hiding them brings up a card about it. */
@Composable
private fun HideStatusBar(hide: Boolean) {
    val window = LocalActivity.current?.window ?: return
    DisposableEffect(hide) {
        val bars = WindowCompat.getInsetsController(window, window.decorView)
        bars.systemBarsBehavior = WindowInsetsControllerCompat.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE
        if (hide) bars.hide(WindowInsetsCompat.Type.statusBars())
        onDispose { if (hide) bars.show(WindowInsetsCompat.Type.statusBars()) }
    }
}

/** Lets what is on both faces of the player glide from its place on one to its place on the other. */
@OptIn(ExperimentalSharedTransitionApi::class)
private class Stage(private val shared: SharedTransitionScope, private val side: AnimatedVisibilityScope, private val ms: Int) {
    @Composable
    fun glide(name: String): Modifier = with(shared) {
        Modifier.sharedElement(rememberSharedContentState(name), side, boundsTransform = { _, _ -> brisk(ms) })
    }

    /** The same for words: never cut short on the way. */
    @Composable
    fun glideWords(name: String): Modifier = with(shared) { glide(name).skipToLookaheadSize() }
}

/** Tells the picture behind the player where the ring is. */
private fun Modifier.lensAt(tell: (Lens) -> Unit): Modifier = onGloballyPositioned { tell(Lens(it.boundsInRoot().center, it.size.width / 2f)) }

/** Only the song. */
@Composable
private fun SongAlone(stage: Stage, show: Show, now: Now, wave: FloatArray?, part: () -> Float, onTap: () -> Unit) {
    val look = LocalLook.current
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val aside = maxWidth > maxHeight
        val room = if (aside) minOf(maxHeight - EDGE * 2, 420.dp) else minOf(maxHeight * .5f, maxWidth - EDGE * 2, 420.dp)
        val ring = @Composable {
            Ring(wave, part, null, {}, stage.glide("ring").size(room)) { Box(Modifier.fillMaxSize().lensAt { show.lens = it }) }
        }
        Row(Modifier.fillMaxSize().padding(horizontal = EDGE), Arrangement.spacedBy(32.dp), Alignment.CenterVertically) {
            if (aside) ring()
            Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                if (!aside) {
                    ring()
                    Spacer(Modifier.height(28.dp))
                }
                Echoing(now.id, stage.glideWords("title")) { Words(now.title, size = 24, lines = 2, align = TextAlign.Center) }
                Echoing(now.id, Modifier.padding(top = 2.dp).then(stage.glideWords("artist"))) { Words(now.artist, size = 16, color = look.muted, align = TextAlign.Center) }
            }
        }
        Box(Modifier.matchParentSize().clickable(null, null, onClickLabel = "Show the controls", onClick = onTap))
    }
}

@Composable
private fun Controls(
    stage: Stage, show: Show, model: AppModel, now: Now, wave: FloatArray?, part: MutableFloatState,
    onSound: () -> Unit, onSettings: () -> Unit, onQueue: () -> Unit, onSong: (() -> Unit)?, onLyrics: (() -> Unit)?,
) {
    val look = LocalLook.current
    val sound by Sound.params.collectAsStateWithLifecycle()
    val hearts by Lists.hearts.collectAsStateWithLifecycle()
    val mine by Sound.mine.collectAsStateWithLifecycle()
    var held by remember(now.id) { mutableStateOf<Float?>(null) }        // where a finger holds the needle
    val at = { held ?: part.floatValue }
    val drop = {
        held?.let {
            part.floatValue = it
            model.seek(it * now.seconds)
        }
        held = null
    }
    val page = rememberScrollState()                         // only on a low screen: else a finger that goes down closes the player
    BoxWithConstraints(Modifier.fillMaxSize()) {
        // As much room below as the buttons take above: so everything is in the middle of the screen.
        val tall = maxHeight > maxWidth
        BoxWithConstraints(Modifier.fillMaxSize().padding(top = 56.dp, bottom = if (tall) 56.dp else 0.dp)) {
            val high = maxHeight
            val room = if (tall) minOf(high - REST, maxWidth - EDGE * 2, 380.dp).coerceAtLeast(130.dp) else (high - EDGE).coerceAtMost(420.dp)
            val ring = @Composable {
                Ring(wave, at, { held = it }, drop, stage.glide("ring").size(room), { "${clock(at() * now.seconds / sound.speed)} of ${clock(now.seconds / sound.speed)}" }, model::toggle) { Box(Modifier.fillMaxSize().lensAt { show.lens = it }) }
            }
            Row(Modifier.fillMaxSize().padding(horizontal = EDGE), Arrangement.spacedBy(32.dp), Alignment.CenterVertically) {
                if (!tall) ring()
                Column(Modifier.weight(1f).verticalScroll(page, page.maxValue > 0).heightIn(min = high), Arrangement.Center, Alignment.CenterHorizontally) {
                    if (tall) ring()
                    Row(Modifier.padding(top = if (tall) 18.dp else 0.dp), verticalAlignment = Alignment.CenterVertically) {
                        val loved = now.id in hearts
                        if (now.id > 0) IconButton(Icon.Heart, if (loved) "Remove from favourites" else "Add to favourites", { model.heart(now.id) }, Modifier.offset(x = (-12).dp), loved, true)
                        else Spacer(Modifier.width(48.dp))
                        Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                            Echoing(now.id, stage.glideWords("title")) { Words(now.title, size = 24, align = TextAlign.Center) }
                            Echoing(now.id, stage.glideWords("artist")) { Words(now.artist, size = 16, color = look.muted, align = TextAlign.Center) }
                        }
                        if (onSong != null) IconButton(Icon.More, "More", onSong, Modifier.offset(x = 12.dp))
                        else Spacer(Modifier.width(48.dp))
                    }
                    Passed(at, now.seconds / sound.speed)
                    Row(Modifier.fillMaxWidth().padding(top = 18.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                        IconButton(Icon.Shuffle, "Shuffle", model::shuffle, Modifier.offset(x = (-12).dp), now.shuffle)
                        SkipButton(false, { model.skip(false) })
                        Rings(now.playing, look.accent, 76.dp) { PlayButton(now.playing, model::toggle) }
                        SkipButton(true, { model.skip(true) })
                        IconButton(
                            if (now.repeat == Player.REPEAT_MODE_ONE) Icon.RepeatOne else Icon.Repeat,
                            when (now.repeat) {
                                Player.REPEAT_MODE_ONE -> "Repeats this song"
                                Player.REPEAT_MODE_ALL -> "Repeats all"
                                else -> "Does not repeat"
                            },
                            model::repeat, Modifier.offset(x = 12.dp), now.repeat != Player.REPEAT_MODE_OFF,
                        )
                    }
                    Row(
                        Modifier.padding(top = 20.dp).heightIn(min = 48.dp).clip(RoundedCornerShape(50))
                            .background(if (sound == PRESETS[0].second) look.surface else look.chipOn)
                            .border(1.dp, if (look.plain || sound != PRESETS[0].second) look.chipOnEdge else look.line, RoundedCornerShape(50))
                            .clickable(role = Role.Button, onClickLabel = "Change the sound", onClick = onSound).padding(horizontal = 18.dp),
                        Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
                    ) {
                        Line(Icon.Sliders, look.text, 20.dp)
                        Words(if (sound == PRESETS[0].second) "Change the sound" else (PRESETS + mine).firstOrNull { it.second == sound }?.first ?: "My sound", size = 16)
                        Line(Icon.Up, look.muted, 18.dp)
                    }
                }
            }
        }
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(56.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(Icon.Down, "Back to the songs", { model.open.value = false }, line = 28.dp)
            Spacer(Modifier.weight(1f))
            if (onLyrics != null) IconButton(Icon.Lyrics, "Lyrics", onLyrics)
            IconButton(Icon.Queue, "Up next", onQueue)
            IconButton(Icon.Settings, "Theme and sleep timer", onSettings)
        }
    }
}

/**
 * How much of the song was heard, and when the music stops by itself. As long as it is heard, not as long as it is in
 * the file. On its own, so that a second that passes draws these few words again and not the whole screen.
 */
@Composable
private fun Passed(at: () -> Float, seconds: Float) {
    val place by rememberUpdatedState(at)
    val timer by Sleep.timer.collectAsStateWithLifecycle()
    val long by rememberUpdatedState(seconds)
    val text by remember { derivedStateOf { listOfNotNull("${clock(place() * long)}  /  ${clock(long)}", Sleep.left(timer)?.let { "stops $it" }).joinToString("   ·   ") } }
    Words(text, Modifier.padding(top = 14.dp), 14, LocalLook.current.muted)
}

@Composable
private fun Quietly(icon: Icon, text: String, onClick: () -> Unit) = Row(
    Modifier.offset(x = (-8).dp).height(48.dp).clip(RoundedCornerShape(14.dp)).clickable(role = Role.Button, onClick = onClick).padding(start = 6.dp, end = 12.dp),
    Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
) {
    Line(icon, LocalLook.current.accent, 18.dp)
    Words(text)
}

/** How it sounds. */
@Composable
fun SoundSheet(onKeep: () -> Unit) {
    val context = LocalContext.current
    val mine by Sound.mine.collectAsStateWithLifecycle()
    val p by Sound.params.collectAsStateWithLifecycle()
    val look = LocalLook.current
    var more by rememberSaveable { mutableStateOf(p.pitch != 0f || !p.keepPitch || p.telephone) }
    if (!Engine.works) Words("This phone can't change the sound. Songs play as they are.", Modifier.padding(start = EDGE, end = EDGE, top = 20.dp), 15, look.muted, lines = 3)
    Row(Modifier.fillMaxWidth().padding(top = 20.dp, bottom = 8.dp).horizontalScroll(rememberScrollState()).padding(horizontal = EDGE), Arrangement.spacedBy(8.dp)) {
        for ((name, preset) in PRESETS + mine) Chip(name, p == preset, { Sound.set(preset) })
    }
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(start = EDGE, end = EDGE, bottom = 12.dp)) {
        SliderRow("Speed", p.speed, .5f, 2f, .01f, "%.2f×".format(p.speed), { Sound.set(p.copy(speed = it)) }, 1f)
        SliderRow("Reverb", p.reverb, 0f, 1f, .01f, "${(p.reverb * 100).roundToInt()}%", { Sound.set(p.copy(reverb = it)) })
        SliderRow("Bass", p.bass, 0f, 1f, .5f / MOST_BASS_DB, "+%.1f dB".format(p.bass * MOST_BASS_DB), { Sound.set(p.copy(bass = it)) })
        val own = mine.firstOrNull { it.second == p }?.first
        if (own != null) Quietly(Icon.Bin, "Delete “$own”") { Sound.forget(context, own) }
        else if (PRESETS.none { it.second == p }) Quietly(Icon.Plus, "Keep this sound", onKeep)
        val turn by animateFloatAsState(if (more) 90f else 0f, label = "more")
        Row(
            Modifier.offset(x = (-8).dp).height(48.dp).clip(RoundedCornerShape(14.dp)).clickable(role = Role.Button) { more = !more }.padding(start = 6.dp, end = 12.dp),
            Arrangement.spacedBy(8.dp), Alignment.CenterVertically,
        ) {
            Line(Icon.Chevron, look.muted, 18.dp, Modifier.rotate(turn))
            Words("Pitch and more effects", color = look.muted)
        }
        AnimatedVisibility(more) {
            Column(Modifier.padding(bottom = 6.dp)) {
                val steps = p.pitch.roundToInt()
                SliderRow("Pitch", p.pitch, -12f, 12f, 1f, if (steps > 0) "+$steps" else "$steps".replace('-', '−'), { Sound.set(p.copy(pitch = it)) }, 0f, true)
                SwitchRow("Keep the pitch when speed changes", p.keepPitch) { Sound.set(p.copy(keepPitch = it)) }
                SwitchRow("Underwater", p.underwater) { Sound.set(p.copy(underwater = it)) }
                SwitchRow("Telephone", p.telephone) { Sound.set(p.copy(telephone = it)) }
                SwitchRow("8D, best with headphones", p.eightD) { Sound.set(p.copy(eightD = it)) }
            }
        }
    }
}
