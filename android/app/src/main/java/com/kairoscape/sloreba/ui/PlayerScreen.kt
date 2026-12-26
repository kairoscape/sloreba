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
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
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
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalAccessibilityManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.media3.common.Player
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.library.Favourites
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.sound.MOST_BASS_DB
import com.kairoscape.sloreba.sound.PRESETS
import com.kairoscape.sloreba.sound.Sound
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlin.math.roundToInt

private val EDGE = 24.dp                          // left and right of everything
private val REST = 354.dp                        // what everything but the cover needs
private const val QUIET_MS = 6000L               // so long after the last touch the controls step away

/**
 * The song that plays. While nobody touches it, only the song is there: its cover, or without one its shape,
 * in front of the moving theme. A tap brings the controls back. covered: something else lies over it.
 */
@OptIn(ExperimentalSharedTransitionApi::class)
@Composable
fun PlayerScreen(model: AppModel, covered: Boolean, onSound: () -> Unit, onSettings: () -> Unit) {
    val now by model.now.collectAsStateWithLifecycle()
    BackHandler(!covered) { model.open.value = false }
    val at = now ?: return
    val context = LocalContext.current
    val songs by model.songs.collectAsStateWithLifecycle()
    val song: Song? = remember(songs, at.id) { songs?.firstOrNull { it.id == at.id } }
    val wave by produceState<FloatArray?>(null, song) {
        value = null
        value = song?.let { model.waves.of(it) }
    }
    val cover by produceState<ImageBitmap?>(null, song) {        // the last one stays until the next is there
        value = song?.let { withContext(Dispatchers.IO) { coverOf(context, it.uri)?.asImageBitmap() } }
    }
    val part = remember(at.id) { mutableFloatStateOf(if (at.seconds > 0) model.position() / at.seconds else 0f) }
    LaunchedEffect(at.id, at.playing, at.seconds) {
        while (true) {
            if (at.seconds > 0) part.floatValue = (model.position() / at.seconds).coerceIn(0f, 1f)
            delay(if (at.playing) 200 else 1000)
        }
    }

    var quiet by remember { mutableStateOf(false) }
    var touched by remember { mutableStateOf(false) }
    val help = LocalAccessibilityManager.current                // who needs longer gets longer, a screen reader for ever
    LaunchedEffect(quiet, touched, covered, at.playing) {
        if (!at.playing) quiet = false
        if (quiet || touched || covered || !at.playing) return@LaunchedEffect
        delay(help?.calculateRecommendedTimeoutMillis(QUIET_MS, containsIcons = true, containsText = true, containsControls = true) ?: QUIET_MS)
        quiet = true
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
            transitionSpec = { if (targetState) fadeIn(tween(700, 200)) togetherWith fadeOut(tween(500)) else fadeIn(tween(260)) togetherWith fadeOut(tween(160)) },
        ) { still ->
            val stage = Stage(this@SharedTransitionLayout, this, if (quiet) 800 else 320)
            if (still) SongAlone(stage, at, cover, wave, { part.floatValue }) { quiet = false }
            else Controls(stage, model, at, cover, wave, part, onSound, onSettings)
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
        Modifier.sharedElement(rememberSharedContentState(name), side, boundsTransform = { _, _ -> tween(ms) })
    }
}

@Composable
private fun Cover(stage: Stage, cover: ImageBitmap, size: Dp, modifier: Modifier = Modifier) =
    Image(cover, null, modifier.then(stage.glide("cover")).size(size).clip(RoundedCornerShape(18.dp)), contentScale = ContentScale.Crop)

/** Only the song. */
@Composable
private fun SongAlone(stage: Stage, now: Now, cover: ImageBitmap?, wave: FloatArray?, part: () -> Float, onTap: () -> Unit) {
    val look = LocalLook.current
    BoxWithConstraints(Modifier.fillMaxSize()) {
        val side = minOf(maxWidth - EDGE * 2, maxHeight - 120.dp, 420.dp).coerceAtLeast(130.dp)
        val high = (maxHeight * .4f).coerceAtMost(320.dp)
        Column(Modifier.fillMaxSize().padding(horizontal = EDGE), Arrangement.Center, Alignment.CenterHorizontally) {
            if (cover != null) Cover(stage, cover, side)
            else Waveform(wave, part, {}, {}, stage.glide("wave").fillMaxWidth().height(high), needle = false)
            Words(now.title, Modifier.padding(top = 28.dp).then(stage.glide("title")), 24, lines = 2, align = TextAlign.Center)
            Words(now.artist, Modifier.padding(top = 2.dp).then(stage.glide("artist")), 16, look.muted, align = TextAlign.Center)
        }
        Box(Modifier.matchParentSize().clickable(null, null, onClickLabel = "Show the controls", onClick = onTap))
    }
}

@Composable
private fun Controls(
    stage: Stage, model: AppModel, now: Now, cover: ImageBitmap?, wave: FloatArray?, part: MutableFloatState,
    onSound: () -> Unit, onSettings: () -> Unit,
) {
    val look = LocalLook.current
    val sound by Sound.params.collectAsStateWithLifecycle()
    val hearts by Favourites.ids.collectAsStateWithLifecycle()
    var held by remember(now.id) { mutableStateOf<Float?>(null) }        // where a finger holds the needle
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(56.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            IconButton(Icon.Down, "Back to the songs", { model.open.value = false }, line = 28.dp)
            IconButton(Icon.Settings, "Theme and sleep timer", onSettings)
        }
        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
            val high = maxHeight
            val beside = maxWidth > high && cover != null                    // the phone lies on its side
            val room = if (beside) (high - EDGE).coerceAtMost(420.dp) else minOf(high - REST, maxWidth - EDGE * 2).coerceIn(130.dp, 420.dp)
            Row(Modifier.fillMaxSize().padding(horizontal = EDGE), Arrangement.spacedBy(32.dp), Alignment.CenterVertically) {
                if (beside) cover?.let { Cover(stage, it, room) }
                Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).heightIn(min = high), Arrangement.Center) {
                    if (!beside) cover?.let { Cover(stage, it, room, Modifier.align(Alignment.CenterHorizontally).padding(bottom = 22.dp)) }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f).padding(end = 8.dp)) {
                            Words(now.title, stage.glide("title"), 24)
                            Words(now.artist, stage.glide("artist"), 16, look.muted)
                        }
                        val loved = now.id in hearts
                        IconButton(Icon.Heart, if (loved) "Remove from favourites" else "Add to favourites", { model.heart(now.id) }, Modifier.offset(x = 12.dp), loved, true)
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
                        // Without a cover, the song's own shape is what there is to look at.
                        Modifier.padding(top = 12.dp).then(stage.glide("wave")).fillMaxWidth().height(if (cover != null) 60.dp else (60.dp + room * .6f).coerceAtMost(220.dp)),
                    )
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), Arrangement.SpaceBetween) {
                        // As long as it is heard, not as long as it is in the file.
                        Words(clock((held ?: part.floatValue) * now.seconds / sound.speed), size = 14, color = look.muted)
                        Words(clock(now.seconds / sound.speed), size = 14, color = look.muted)
                    }
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                        IconButton(Icon.Shuffle, "Shuffle", model::shuffle, Modifier.offset(x = (-12).dp), now.shuffle)
                        SkipButton(false, { model.skip(false) })
                        PlayButton(now.playing, model::toggle)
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
                        Modifier.align(Alignment.CenterHorizontally).padding(top = 20.dp).height(48.dp).clip(RoundedCornerShape(50))
                            .clickable(role = Role.Button, onClickLabel = "Change the sound", onClick = onSound).padding(horizontal = 18.dp),
                        Arrangement.spacedBy(10.dp), Alignment.CenterVertically,
                    ) {
                        Line(Icon.Sliders, look.muted, 20.dp)
                        Words(PRESETS.firstOrNull { it.second == sound }?.first ?: "My sound", size = 16)
                    }
                }
            }
        }
    }
}

/** How it sounds. */
@Composable
fun SoundSheet() {
    val p by Sound.params.collectAsStateWithLifecycle()
    val look = LocalLook.current
    var more by rememberSaveable { mutableStateOf(p.pitch != 0f || !p.keepPitch || p.telephone) }
    Row(Modifier.fillMaxWidth().padding(top = 20.dp, bottom = 8.dp).horizontalScroll(rememberScrollState()).padding(horizontal = EDGE), Arrangement.spacedBy(8.dp)) {
        for ((name, preset) in PRESETS) Chip(name, p == preset, { Sound.set(preset) })
    }
    Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(start = EDGE, end = EDGE, bottom = 12.dp)) {
        SliderRow("Speed", p.speed, .5f, 2f, .01f, "%.2f×".format(p.speed), { Sound.set(p.copy(speed = it)) }, 1f)
        SliderRow("Reverb", p.reverb, 0f, 1f, .01f, "${(p.reverb * 100).roundToInt()}%", { Sound.set(p.copy(reverb = it)) })
        SliderRow("Bass", p.bass, 0f, 1f, .5f / MOST_BASS_DB, "+%.1f dB".format(p.bass * MOST_BASS_DB), { Sound.set(p.copy(bass = it)) })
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
