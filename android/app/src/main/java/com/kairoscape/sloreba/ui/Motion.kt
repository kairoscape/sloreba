package com.kairoscape.sloreba.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.FiniteAnimationSpec
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.kairoscape.sloreba.sound.Sound
import kotlin.math.roundToInt

/** Quick to answer and slow to end, as a sound dies away in a large room. */
val Tail = CubicBezierEasing(.14f, .9f, .22f, 1f)

/** What moves goes as fast as the song does: slowed music, slower screens. Never so slow that anyone waits. */
fun <T> slow(ms: Int, wait: Int = 0): FiniteAnimationSpec<T> = Sound.params.value.speed.let { speed ->
    val k = (1 / speed).coerceIn(.8f, 1.35f)
    tween((ms * k).roundToInt(), (wait * k).roundToInt(), Tail)
}

private const val ECHOES = 3

/**
 * Something new comes in from the right, and echoes of it follow, each one later and fainter, until they fall into
 * one. key: what it is; a new one starts it.
 */
@Composable
fun Echoing(key: Any?, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    val gone = remember { Animatable(1f) }
    val first = remember { booleanArrayOf(true) }
    LaunchedEffect(key) {
        if (first[0]) first[0] = false                       // the screen itself is just coming in
        else {
            gone.snapTo(0f)
            gone.animateTo(1f, slow(1100))
        }
    }
    Box(modifier.graphicsLayer { clip = false }.drawWithContent {
        val t = gone.value
        if (t >= 1f) drawContent()
        else for (i in ECHOES downTo 0) {
            val left = 1 - ((t - i * .07f) / (1 - i * .07f)).coerceIn(0f, 1f)
            val alpha = if (i == 0) 1 - left * left else (1 - t) * .42f / i
            drawContext.canvas.saveLayerAlpha(this, alpha)
            drawContext.transform.translate(left * 46.dp.toPx() + i * (1 - t) * 11.dp.toPx(), 0f)
            this@drawWithContent.drawContent()
            drawContext.canvas.restore()
        }
    }) { content() }
}

private fun androidx.compose.ui.graphics.Canvas.saveLayerAlpha(at: androidx.compose.ui.graphics.drawscope.DrawScope, alpha: Float) {
    val room = 80 * at.density
    saveLayer(
        androidx.compose.ui.geometry.Rect(-room, -room, at.size.width + room, at.size.height + room),
        androidx.compose.ui.graphics.Paint().apply { this.alpha = alpha.coerceIn(0f, 1f) },
    )
}

/** Rings go out from it when beat changes, one after the other, as from a drop that falls into still water. */
@Composable
fun Rings(beat: Any?, color: Color, size: Dp, content: @Composable () -> Unit) {
    val far = remember { Animatable(1f) }
    val first = remember { booleanArrayOf(true) }
    LaunchedEffect(beat) {
        if (first[0]) first[0] = false
        else {
            far.snapTo(0f)
            far.animateTo(1f, slow(1500))
        }
    }
    Box(Modifier.drawBehind {
        val t = far.value
        if (t < 1f) for (i in 0 until ECHOES) {
            val u = ((t - i * .16f) / (1 - i * .16f)).coerceIn(0f, 1f)
            if (u > 0f) drawCircle(
                color.copy(alpha = (1 - u) * (1 - u) * (.55f - i * .14f)), size.toPx() / 2 * (.95f + u * (.9f - i * .12f)),
                Offset(this.size.width / 2, this.size.height / 2), style = Stroke((3f - 2 * u).dp.toPx()),
            )
        }
    }) { content() }
}

/** Another list: it comes up a little, slowly, and is there. */
@Composable
fun Arriving(key: Any?, content: @Composable BoxScope.() -> Unit) {
    val here = remember { Animatable(0f) }
    LaunchedEffect(key) {
        here.snapTo(0f)
        here.animateTo(1f, slow(650))
    }
    Box(Modifier.fillMaxSize().graphicsLayer {
        alpha = here.value
        translationY = (1 - here.value) * 28.dp.toPx()
    }, content = content)
}
