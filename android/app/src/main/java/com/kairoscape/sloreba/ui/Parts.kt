package com.kairoscape.sloreba.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitHorizontalTouchSlopOrCancellation
import androidx.compose.foundation.gestures.drag
import androidx.compose.foundation.gestures.horizontalDrag
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.ProgressBarRangeInfo
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.progressBarRangeInfo
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.setProgress
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin

private var cabin: FontFamily? = null

@Composable
private fun font(): FontFamily = cabin ?: LocalContext.current.assets.let { a ->
    FontFamily(
        Font("fonts/Cabin-Medium.ttf", a, FontWeight.Medium), Font("fonts/Cabin-SemiBold.ttf", a, FontWeight.SemiBold),
        Font("fonts/Cabin-Bold.ttf", a, FontWeight.Bold),
    )
}.also { cabin = it }

@Composable
fun Words(
    text: String, modifier: Modifier = Modifier, size: Int = 16, color: Color = LocalLook.current.text,
    weight: FontWeight = FontWeight.SemiBold, lines: Int = 1, align: TextAlign = TextAlign.Start,
) = BasicText(
    text, modifier, TextStyle(color = color, fontSize = size.sp, fontWeight = weight, fontFamily = font(), textAlign = align, fontFeatureSettings = "tnum"),
    overflow = TextOverflow.Ellipsis, maxLines = lines,
)

@Composable
fun wordStyle(size: Int, color: Color) = TextStyle(color = color, fontSize = size.sp, fontWeight = FontWeight.SemiBold, fontFamily = font())

/** A quiet round button with a line icon. On: in the accent colour, with a dot below, or filled. */
@Composable
fun IconButton(icon: Icon, name: String, onClick: () -> Unit, modifier: Modifier = Modifier, on: Boolean = false, fills: Boolean = false, size: Dp = 48.dp, line: Dp = 24.dp) {
    val look = LocalLook.current
    val color = if (on) look.accent else look.muted
    Box(
        modifier.size(size).clip(CircleShape).clickable(role = Role.Button, onClickLabel = name, onClick = onClick)
            .semantics { contentDescription = name },
        Alignment.Center,
    ) {
        Line(icon, color, line, full = on && fills)
        if (on && !fills) Box(Modifier.align(Alignment.BottomCenter).padding(bottom = 5.dp).size(4.dp).background(look.accent, CircleShape))
    }
}

/** Round play/pause button, with a thin ring of glass around it. */
@Composable
fun PlayButton(playing: Boolean, onClick: () -> Unit, size: Dp = 76.dp) {
    val look = LocalLook.current
    val touch = remember { MutableInteractionSource() }
    val down by touch.collectIsPressedAsState()
    Canvas(
        Modifier.size(size).clip(CircleShape).clickable(touch, null, role = Role.Button, onClick = onClick)
            .semantics { contentDescription = if (playing) "Pause" else "Play" },
    ) {
        scale(this.size.width / 68, Offset.Zero) {
            val c = Offset(34f, 34f)
            if (!look.plain) drawCircle(if (playing) look.accent.copy(alpha = .22f) else look.text.copy(alpha = .10f), 33.5f, c)
            drawCircle(look.play, if (down) 27.5f else 29f, c)
            if (playing) {
                for (dx in floatArrayOf(-8f, 2.5f)) drawRoundRect(look.playInk, Offset(34 + dx, 24f), Size(5.5f, 20f), CornerRadius(2f))
            } else {
                val shape = Path().apply { moveTo(28.5f, 25f); lineTo(28.5f, 43f); lineTo(43.5f, 34f); close() }
                drawPath(shape, look.playInk)
                drawPath(shape, look.playInk, style = Stroke(3f, cap = StrokeCap.Round, join = StrokeJoin.Round))
            }
        }
    }
}

/** Previous / next song: a bar and a triangle. */
@Composable
fun SkipButton(forward: Boolean, onClick: () -> Unit, size: Dp = 52.dp) {
    val look = LocalLook.current
    val color = look.text
    Canvas(
        Modifier.size(size).clip(CircleShape).clickable(role = Role.Button, onClick = onClick)
            .semantics { contentDescription = if (forward) "Next song" else "Previous song" },
    ) {
        val k = this.size.width / 48
        scale(if (forward) k else -k, k, Offset(this.size.width / 2, 0f)) {
            val x = this.size.width / 2
            val shape = Path().apply { moveTo(x - 7, 16f); lineTo(x - 7, 32f); lineTo(x + 5, 24f); close() }
            drawPath(shape, color)
            drawPath(shape, color, style = Stroke(2f, join = StrokeJoin.Round))
            drawRoundRect(color, Offset(x + 6, 15f), Size(3f, 18f), CornerRadius(1.5f))
        }
    }
}

/** One of the ready-made sounds. */
@Composable
fun Chip(text: String, on: Boolean, onClick: () -> Unit, modifier: Modifier = Modifier) {
    val look = LocalLook.current
    val shape = RoundedCornerShape(50)
    Box(
        modifier.heightIn(min = 40.dp).clip(shape).background(if (!on) look.surface else if (look.plain) look.accent else look.chipOn)
            .then(if (on || look.plain) Modifier.border(1.dp, if (on) look.chipOnEdge else look.off, shape) else Modifier)
            .selectable(on, role = Role.RadioButton, onClick = onClick).padding(horizontal = 14.dp),
        Alignment.Center,
    ) { Words(text, size = 15, color = if (on && look.plain) look.accentText else look.text) }
}

/**
 * Follows a finger that goes sideways or taps, and leaves the rest to the page that scrolls. Says where the
 * finger is, from 0 to 1, and when it is done.
 */
private fun Modifier.sideways(onMove: (Float) -> Unit, onDone: () -> Unit, edge: Dp): Modifier = pointerInput(Unit) {
    val e = edge.toPx()
    fun f(x: Float) = ((x - e) / max(1f, size.width - 2 * e)).coerceIn(0f, 1f)
    awaitEachGesture {
        val down = awaitFirstDown()
        val moved = awaitHorizontalTouchSlopOrCancellation(down.id) { change, _ -> change.consume(); onMove(f(change.position.x)) }
        if (moved != null) {
            horizontalDrag(moved.id) { it.consume(); onMove(f(it.position.x)) }
            onDone()
        } else if (currentEvent.changes.all { !it.pressed && !it.isConsumed }) {
            onMove(f(down.position.x))
            onDone()
        }
    }
}

/** So much room as these words need when the phone shows larger text, but never so much that no slider is left. */
@Composable
private fun room(dp: Int): Dp = (dp * LocalDensity.current.fontScale.coerceIn(1f, 1.6f)).dp

/** Label, slider, value. rest: where nothing is changed, marked with a dot and easy to hit. */
@Composable
fun SliderRow(
    label: String, value: Float, from: Float, to: Float, step: Float, shown: String, onChange: (Float) -> Unit,
    rest: Float? = null, middle: Boolean = false,
) {
    val look = LocalLook.current
    val change by rememberUpdatedState(onChange)
    val current by rememberUpdatedState(value)
    val touch = LocalHapticFeedback.current
    fun set(f: Float) {
        var v = (from + f * (to - from)) / step
        v = v.roundToInt() * step
        if (rest != null && abs(v - rest) < (to - from) * .015f) v = rest
        if (abs(v - current) > step / 10) {
            if (rest != null && v == rest) touch.performHapticFeedback(HapticFeedbackType.SegmentTick)
            change(v.coerceIn(from, to))
        }
    }
    Row(
        Modifier.fillMaxWidth().height(48.dp).clearAndSetSemantics {
            contentDescription = label
            stateDescription = shown
            progressBarRangeInfo = ProgressBarRangeInfo(value, from..to)
            setProgress { change(it.coerceIn(from, to)); true }
        },
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Words(label, Modifier.width(room(62)))
        Canvas(Modifier.weight(1f).height(48.dp).sideways(::set, {}, 10.dp)) {
            val r = 10.dp.toPx()
            val y = size.height / 2
            val thick = 7.dp.toPx()
            val span = size.width - 2 * r
            fun x(v: Float) = r + (v - from) / (to - from) * span
            val knob = x(value)
            drawLine(look.groove, Offset(r, y), Offset(size.width - r, y), thick, StrokeCap.Round)
            val start = if (middle && rest != null) x(rest) else r
            if (abs(knob - start) > 1) {
                drawLine(Brush.horizontalGradient(listOf(look.accentFar, look.accent), r, size.width - r), Offset(start, y), Offset(knob, y), thick, StrokeCap.Round)
            }
            if (rest != null) drawCircle(look.text.copy(alpha = .8f), 1.7.dp.toPx(), Offset(x(rest), y))
            drawCircle(Color.Black.copy(alpha = .18f), r * 1.12f, Offset(knob, y + 1.dp.toPx()))
            drawCircle(look.play, r, Offset(knob, y))
        }
        Words(shown, Modifier.width(room(66)), align = TextAlign.End)
    }
}

/** On or off, with a small switch. */
@Composable
fun SwitchRow(label: String, on: Boolean, onChange: (Boolean) -> Unit) {
    val look = LocalLook.current
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange),
        Arrangement.SpaceBetween, Alignment.CenterVertically,
    ) {
        Words(label, Modifier.weight(1f).padding(end = 12.dp), lines = 2)
        Canvas(Modifier.size(44.dp, 26.dp)) {
            drawRoundRect(if (on) look.accent else look.off, cornerRadius = CornerRadius(size.height / 2))
            drawCircle(if (on) look.accentText else look.play, size.height / 2 - 4.dp.toPx(), Offset(if (on) size.width - size.height / 2 else size.height / 2, size.height / 2))
        }
    }
}

/** The song's shape with a needle where it is now. Tap or drag to jump. */
@Composable
fun Waveform(wave: FloatArray?, fraction: () -> Float, onMove: (Float) -> Unit, onDone: () -> Unit, modifier: Modifier = Modifier, needle: Boolean = true) {
    val look = LocalLook.current
    val move by rememberUpdatedState(onMove)
    val done by rememberUpdatedState(onDone)
    val grown = remember { Animatable(if (wave == null) 0f else 1f) }        // the shape grows out of the line once it is known
    LaunchedEffect(wave == null) { if (wave == null) grown.snapTo(0f) else grown.animateTo(1f, brisk(450)) }
    Box(
        modifier.sideways({ move(it) }, { done() }, 0.dp).semantics { contentDescription = "Song position" }.drawWithCache {
            val w = size.width
            val h = size.height
            val bar = 2.6.dp.toPx()
            val n = wave?.let { minOf(it.size, (w / 4.6.dp.toPx()).toInt()).coerceAtLeast(1) } ?: 0
            val bars = Path()
            for (i in 0 until n) {                           // each as loud as the loudest part it stands for
                var v = 0f
                for (k in i * wave!!.size / n until max((i + 1) * wave.size / n, i * wave.size / n + 1)) v = max(v, wave[k])
                val high = max(3.dp.toPx(), (.08f + .92f * v.pow(1.25f)) * h)
                val x = i * w / n + (w / n - bar) / 2
                bars.addRoundRect(androidx.compose.ui.geometry.RoundRect(x, (h - high) / 2, x + bar, (h + high) / 2, CornerRadius(bar / 2)))
            }
            val played = Brush.horizontalGradient(listOf(look.accentFar, look.accent), 0f, w)
            val thin = 2.dp.toPx()
            onDrawBehind {
                val head = (fraction() * w).coerceIn(0f, w)
                if (wave == null) {
                    drawRect(look.groove, Offset(0f, h / 2 - thin / 2), Size(w, thin))
                    drawRect(played, Offset(0f, h / 2 - thin / 2), Size(head, thin))
                } else scale(1f, grown.value.coerceAtLeast(.01f)) {
                    clipRect(left = head) { drawPath(bars, look.waveRest) }
                    clipRect(right = head) { drawPath(bars, played) }
                }
                val high = minOf(h, 24.dp.toPx()).let { it + (h - it) * grown.value }
                if (needle && head > 0) drawRect(look.text, Offset((head - thin / 2).coerceIn(0f, w - thin), (h - high) / 2), Size(thin, high))
            }
        },
    )
}

/**
 * The song's shape in a circle around its picture, from the top and with the clock. Dragging along it
 * jumps there.
 */
@Composable
fun Ring(wave: FloatArray?, fraction: () -> Float, onMove: ((Float) -> Unit)?, onDone: () -> Unit, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val look = LocalLook.current
    val ahead = look.text.copy(alpha = .42f)
    val move by rememberUpdatedState(onMove)
    val done by rememberUpdatedState(onDone)
    val now by rememberUpdatedState(fraction)
    val grown = remember { Animatable(if (wave == null) 0f else 1f) }
    LaunchedEffect(wave == null) { if (wave == null) grown.snapTo(0f) else grown.animateTo(1f, brisk(450)) }
    val band = 34.dp
    val touch = if (onMove == null) Modifier else Modifier.pointerInput(Unit) {
        fun at(p: Offset) = (atan2(p.x - size.width / 2f, size.height / 2f - p.y) / (2 * PI.toFloat())).let { if (it < 0) it + 1 else it }
        awaitEachGesture {
            val down = awaitFirstDown()
            if ((down.position - Offset(size.width / 2f, size.height / 2f)).getDistance() < size.width / 2f - (band + 10.dp).toPx()) return@awaitEachGesture
            down.consume()
            var last = at(down.position)
            move?.invoke(last)
            drag(down.id) {
                it.consume()
                val next = at(it.position)
                last = if (next - last > .5f) 0f else if (last - next > .5f) 1f else next          // not over the top into the other end
                move?.invoke(last)
            }
            done()
        }
    }
    Box(
        modifier.then(touch).semantics { contentDescription = "Song position" }.drawBehind {
            val n = 120
            val inner = size.width / 2 - band.toPx() + 8.dp.toPx()
            val most = size.width / 2 - inner - 1.dp.toPx()
            val head = now() * n
            for (i in 0 until n) {
                var v = .1f
                if (wave != null) for (k in i * wave.size / n until max((i + 1) * wave.size / n, i * wave.size / n + 1)) v = max(v, wave[k])
                val far = inner + max(3.dp.toPx(), most * v.pow(1.25f) * grown.value)
                val a = 2 * PI.toFloat() * i / n
                val d = Offset(sin(a), -cos(a))
                drawLine(if (i < head) lerp(look.accentFar, look.accent, i / n.toFloat()) else ahead, center + d * inner, center + d * far, 3.dp.toPx(), StrokeCap.Round)
            }
            val a = 2 * PI.toFloat() * now()
            drawCircle(look.text, 5.dp.toPx(), center + Offset(sin(a), -cos(a)) * (inner - 1.dp.toPx()))
        },
        Alignment.Center,
    ) { Box(Modifier.fillMaxSize().padding(band)) { content() } }
}

fun clock(seconds: Float): String {
    val s = max(0, seconds.toInt())
    return if (s < 3600) "%d:%02d".format(s / 60, s % 60) else "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60)
}
