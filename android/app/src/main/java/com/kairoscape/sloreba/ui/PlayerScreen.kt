package com.kairoscape.sloreba.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.foundation.Image
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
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
import androidx.compose.runtime.LaunchedEffect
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
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.media3.common.Player
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.Now
import com.kairoscape.sloreba.library.Favourites
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.sound.MOST_BASS_DB
import com.kairoscape.sloreba.sound.PRESETS
import com.kairoscape.sloreba.sound.Params
import com.kairoscape.sloreba.sound.Sound
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlin.math.roundToInt

private val EDGE = 24.dp                          // left and right of everything
private val REST = 486.dp                        // what everything but the cover needs

@Composable
fun PlayerScreen(model: AppModel, onSettings: () -> Unit) {
    val now by model.now.collectAsStateWithLifecycle()
    val sound by Sound.params.collectAsStateWithLifecycle()
    BackHandler { model.open.value = false }
    val at = now ?: return
    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp).height(56.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
            IconButton(Icon.Down, "Back to the songs", { model.open.value = false }, line = 28.dp)
            IconButton(Icon.Settings, "Theme and sleep timer", onSettings)
        }
        BoxWithConstraints(Modifier.weight(1f).fillMaxWidth()) {
            val high = maxHeight
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).heightIn(min = high), Arrangement.Center) {
                SongPart(model, at, sound.speed, (high - REST).coerceIn(130.dp, 360.dp))
                SoundPart(sound)
            }
        }
    }
}

@Composable
private fun SongPart(model: AppModel, now: Now, speed: Float, room: Dp) {
    val look = LocalLook.current
    val context = LocalContext.current
    val hearts by Favourites.ids.collectAsStateWithLifecycle()
    val songs by model.songs.collectAsStateWithLifecycle()
    val song: Song? = remember(songs, now.id) { songs?.firstOrNull { it.id == now.id } }
    val wave by produceState<FloatArray?>(null, song) {
        value = null
        value = song?.let { model.waves.of(it) }
    }
    val cover by produceState<ImageBitmap?>(null, song) {        // the last one stays until the next is there
        value = song?.let { withContext(Dispatchers.IO) { coverOf(context, it.uri)?.asImageBitmap() } }
    }
    var held by remember(now.id) { mutableStateOf<Float?>(null) }        // where a finger holds the needle
    var part by remember(now.id) { mutableFloatStateOf(if (now.seconds > 0) model.position() / now.seconds else 0f) }
    LaunchedEffect(now.id, now.playing, now.seconds) {
        while (true) {
            if (now.seconds > 0) part = (model.position() / now.seconds).coerceIn(0f, 1f)
            delay(if (now.playing) 200 else 1000)
        }
    }
    Column(Modifier.fillMaxWidth().padding(horizontal = EDGE)) {
        cover?.let {
            Image(it, null, Modifier.align(Alignment.CenterHorizontally).padding(bottom = 18.dp).size(room - 18.dp).clip(RoundedCornerShape(18.dp)), contentScale = ContentScale.Crop)
        }
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f).padding(end = 8.dp)) {
                Words(now.title, size = 24)
                Words(now.artist, size = 16, color = look.muted)
            }
            val loved = now.id in hearts
            IconButton(Icon.Heart, if (loved) "Remove from favourites" else "Add to favourites", { model.heart(now.id) }, Modifier.offset(x = 12.dp), loved, true)
        }
        Waveform(
            wave, { held ?: part }, { held = it },
            {
                held?.let {
                    part = it
                    model.seek(it * now.seconds)
                }
                held = null
            },
            // Without a cover, the song's own shape is what there is to look at.
            Modifier.padding(top = 12.dp).fillMaxWidth().height(if (cover != null) 60.dp else (60.dp + room * .6f).coerceAtMost(190.dp)),
        )
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), Arrangement.SpaceBetween) {
            // As long as it is heard, not as long as it is in the file.
            Words(clock((held ?: part) * now.seconds / speed), size = 14, color = look.muted)
            Words(clock(now.seconds / speed), size = 14, color = look.muted)
        }
        Row(Modifier.fillMaxWidth().padding(top = 4.dp), Arrangement.SpaceBetween, Alignment.CenterVertically) {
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
    }
}

@Composable
private fun SoundPart(p: Params) {
    val look = LocalLook.current
    var more by rememberSaveable { mutableStateOf(p.pitch != 0f || !p.keepPitch || p.telephone) }
    Row(Modifier.fillMaxWidth().padding(top = 18.dp, bottom = 6.dp).horizontalScroll(rememberScrollState()).padding(horizontal = EDGE), Arrangement.spacedBy(8.dp)) {
        for ((name, preset) in PRESETS) Chip(name, p == preset, { Sound.set(preset) })
    }
    Column(Modifier.fillMaxWidth().padding(horizontal = EDGE)) {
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
