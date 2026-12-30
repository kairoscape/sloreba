package com.kairoscape.sloreba.ui

import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.AnimatedVisibilityScope
import androidx.compose.animation.ExperimentalSharedTransitionApi
import androidx.compose.animation.SharedTransitionLayout
import androidx.compose.animation.SharedTransitionScope
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Canvas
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
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableFloatState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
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
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.sound.Engine
import com.kairoscape.sloreba.sound.MOST_BASS_DB
import com.kairoscape.sloreba.sound.PRESETS
import com.kairoscape.sloreba.sound.Sound
import kotlin.math.roundToInt
import kotlinx.coroutines.delay

private val EDGE = 24.dp                          // left and right of everything
private val REST = 354.dp                        // what everything but the picture needs
private const val QUIET_MS = 6000L               // so long after the last touch the controls step away

/**
 * The song that plays. While nobody touches it, only the song is there: its picture, which the background draws
 * (see Art.kt), or without one its shape. A tap brings the controls back. covered: something else lies over it.
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun PlayerScreen(model: AppModel, show: Show, pictured: Boolean, covered: Boolean, onSound: () -> Unit, onSettings: () -> Unit, onQueue: () -> Unit, onSong: (Song) -> Unit) {
    val now by model.now.collectAsStateWithLifecycle()
    BackHandler(!covered) { model.open.value = false }
    val at = now ?: return
    val songs by model.songs.collectAsStateWithLifecycle()
    val song: Song? = remember(songs, at.id) { songs?.firstOrNull { it.id == at.id } }
    val wave by produceState<FloatArray?>(null, song) {
        value = null
        value = song?.let { model.waves.of(it) }
    }
    val part = remember(at.id) { mutableFloatStateOf(if (at.seconds > 0) model.position() / at.seconds else 0f) }
    LaunchedEffect(at.id, at.playing, at.seconds) {
        while (true) {
            if (at.seconds > 0) part.floatValue = (model.position() / at.seconds).coerceIn(0f, 1f)
            delay(if (at.playing) 200 else 1000)
        }
    }

    val quiet = show.quiet
    DisposableEffect(Unit) { onDispose { show.quiet = false } }
    var touched by remember { mutableStateOf(false) }
    val help = LocalAccessibilityManager.current                // who needs longer gets longer, a screen reader for ever
    LaunchedEffect(quiet, touched, covered, at.playing) {
        if (!at.playing) show.quiet = false
        if (quiet || touched || covered || !at.playing) return@LaunchedEffect
        delay(help?.calculateRecommendedTimeoutMillis(QUIET_MS, containsIcons = true, containsText = true, containsControls = true) ?: QUIET_MS)
        show.quiet = true
    }
    HideStatusBar(quiet)

    SharedTransitionLayout(
        Modifier.fillMaxSize().pointerInput(Unit) {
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
            quiet, label = "quiet",
            transitionSpec = { if (targetState) fadeIn(slow(1100, 200)) togetherWith fadeOut(slow(900)) else fadeIn(slow(420)) togetherWith fadeOut(slow(260)) },
        ) { still ->
            val stage = Stage(this@SharedTransitionLayout, this, if (quiet) 1100 else 480)
            if (still) SongAlone(stage, show, at, pictured, wave, { part.floatValue }) { show.quiet = false }
            else Controls(stage, show, model, at, pictured, wave, part, onSound, onSettings, onQueue, song?.let { s -> { onSong(s) } })
        }
    }
}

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
        Modifier.sharedElement(rememberSharedContentState(name), side, boundsTransform = { _, _ -> slow(ms) })
    }
}

/** Tells the picture behind the player where the words begin. */
private fun Modifier.wordsAt(tell: (Offset) -> Unit): Modifier = onGloballyPositioned { tell(it.positionInRoot()) }

/** Only the song. */
@Composable
private fun SongAlone(stage: Stage, show: Show, now: Now, pictured: Boolean, wave: FloatArray?, part: () -> Float, onTap: () -> Unit) {
    val look = LocalLook.current
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val high = (maxHeight * .4f).coerceAtMost(320.dp)
        val aside = pictured && maxWidth > maxHeight                         // the picture is on the left then
        Column(
            Modifier.align(Alignment.CenterEnd).fillMaxHeight().fillMaxWidth(if (aside) .45f else 1f).padding(horizontal = EDGE)
                .padding(bottom = if (pictured && !aside) 56.dp else 0.dp),
            if (pictured && !aside) Arrangement.Bottom else Arrangement.Center, Alignment.CenterHorizontally,
        ) {
            if (!pictured) Waveform(wave, part, {}, {}, stage.glide("wave").fillMaxWidth().height(high), needle = false)
            Column(Modifier.fillMaxWidth().wordsAt { show.alone = it }, horizontalAlignment = Alignment.CenterHorizontally) {
                Echoing(now.id, Modifier.padding(top = if (pictured) 0.dp else 28.dp).then(stage.glide("title"))) { Words(now.title, size = 24, lines = 2, align = TextAlign.Center) }
                Echoing(now.id, Modifier.padding(top = 2.dp).then(stage.glide("artist"))) { Words(now.artist, size = 16, color = look.muted, align = TextAlign.Center) }
            }
            if (pictured) Canvas(Modifier.padding(top = 22.dp).then(stage.glide("wave")).fillMaxWidth().height(2.dp)) {
                drawRect(look.off)
                drawRect(look.accent, size = Size(size.width * part(), size.height))
            }
        }
        Box(Modifier.matchParentSize().clickable(null, null, onClickLabel = "Show the controls", onClick = onTap))
    }
}

@Composable
private fun Controls(
    stage: Stage, show: Show, model: AppModel, now: Now, pictured: Boolean, wave: FloatArray?, part: MutableFloatState,
    onSound: () -> Unit, onSettings: () -> Unit, onQueue: () -> Unit, onSong: (() -> Unit)?,
) {
    val look = LocalLook.current
    val sound by Sound.params.collectAsStateWithLifecycle()
    val hearts by Lists.hearts.collectAsStateWithLifecycle()
    val mine by Sound.mine.collectAsStateWithLifecycle()
    var held by remember(now.id) { mutableStateOf<Float?>(null) }        // where a finger holds the needle
    BoxWithConstraints(Modifier.fillMaxSize()) {
        // Without a picture everything is in the middle of the screen, so there is as much room below as the buttons take above.
        val even = !pictured && maxHeight > maxWidth
        BoxWithConstraints(Modifier.fillMaxSize().padding(top = 56.dp, bottom = if (even) 56.dp else 0.dp)) {
            val high = maxHeight
            val beside = maxWidth > high && pictured                    // the phone lies on its side
            val room = if (beside) (high - EDGE).coerceAtMost(420.dp) else minOf(high - REST, maxWidth - EDGE * 2).coerceIn(130.dp, 420.dp)
            Row(Modifier.fillMaxSize().padding(horizontal = EDGE), Arrangement.spacedBy(32.dp), Alignment.CenterVertically) {
                if (beside) Spacer(Modifier.width(room))
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).heightIn(min = high), if (pictured && !beside) Arrangement.Bottom else Arrangement.Center) {
                    if (pictured && !beside) Spacer(Modifier.height((high - REST).coerceAtLeast(130.dp)))      // the picture is seen here
                    Row(Modifier.wordsAt { show.controls = it }, verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).padding(end = 8.dp)) {
                            Echoing(now.id, stage.glide("title")) { Words(now.title, size = 24) }
                            Echoing(now.id, stage.glide("artist")) { Words(now.artist, size = 16, color = look.muted) }
                        }
                        val loved = now.id in hearts
                        if (now.id > 0) IconButton(Icon.Heart, if (loved) "Remove from favourites" else "Add to favourites", { model.heart(now.id) }, Modifier.offset(x = if (onSong != null) 8.dp else 12.dp), loved, true)
                        if (onSong != null) IconButton(Icon.More, "More", onSong, Modifier.offset(x = 12.dp))
                    }
                    Waveform(
                        wave, { held ?: part.floatValue }, { held = it },
                        {
                            held?.let {
                                part.floatValue = it
                                model.seek(it * now.seconds)
                            }
                            held = null
                        },
                        // Without a picture, the song's own shape is what there is to look at.
                        Modifier.padding(top = 12.dp).then(stage.glide("wave")).fillMaxWidth().height(if (pictured || now.id <= 0L) 60.dp else (60.dp + room * .6f).coerceAtMost(240.dp)),
                    )
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), Arrangement.SpaceBetween) {
                        // As long as it is heard, not as long as it is in the file.
                        Words(clock((held ?: part.floatValue) * now.seconds / sound.speed), size = 14, color = look.muted)
                        Words(clock(now.seconds / sound.speed), size = 14, color = look.muted)
                    }
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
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
                        Modifier.align(Alignment.CenterHorizontally).padding(top = 20.dp, bottom = if (pictured && !beside) 16.dp else 0.dp).heightIn(min = 48.dp).clip(RoundedCornerShape(50))
                            .background(if (sound == PRESETS[0].second) look.surface else look.chipOn)
                            .border(1.dp, if (sound == PRESETS[0].second) look.line else look.chipOnEdge, RoundedCornerShape(50))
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
            IconButton(Icon.Queue, "Up next", onQueue)
            IconButton(Icon.Settings, "Theme and sleep timer", onSettings)
        }
    }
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
