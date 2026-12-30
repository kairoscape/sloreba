package com.kairoscape.sloreba.ui

import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathMeasure
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.vector.PathParser

private const val WIDE = 384f                    // from the end of the tail to the eye
private const val HIGH = 296f

/** The logo: the play sign, and then one slow line around it, along the foot and up to the horns. */
@Composable
fun Snail(modifier: Modifier, color: Color = LocalLook.current.text) {
    val done = remember { Animatable(0f) }
    LaunchedEffect(Unit) { done.animateTo(1f, tween(2600, 150, FastOutSlowInEasing)) }
    val body = remember { PathParser().parsePathString(SNAIL_BODY).toPath() }
    val horns = remember { PathParser().parsePathString(SNAIL_HORNS).toPath() }
    val play = remember { PathParser().parsePathString(SNAIL_PLAY).toPath() }
    val measure = remember { PathMeasure().apply { setPath(body, false) } }
    val part = remember { Path() }
    Canvas(modifier) {
        val k = minOf(size.width / WIDE, size.height / HIGH)
        val t = done.value
        translate(size.width / 2 + SNAIL_MIDDLE * k, size.height / 2) {
            scale(k, Offset.Zero) {
                val sign = (t / .3f).coerceAtMost(1f)
                scale(.7f + .3f * sign, Offset(SNAIL_PLAY_X, SNAIL_PLAY_Y)) {
                    drawPath(play, color.copy(alpha = color.alpha * sign))
                    drawPath(play, color.copy(alpha = color.alpha * sign), style = Stroke(SNAIL_PLAY_CORNER, join = StrokeJoin.Round))
                }
                part.reset()
                measure.getSegment(0f, measure.length * (t / .85f).coerceAtMost(1f), part, true)
                drawPath(part, color, style = Stroke(30f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                val foot = ((t - .5f) / .4f).coerceIn(0f, 1f)             // the trail it leaves
                if (foot > 0) drawLine(color, Offset(0f, SNAIL_FLOOR), Offset(-134f * foot, SNAIL_FLOOR), 30f, StrokeCap.Round)
                val eyes = ((t - .85f) / .15f).coerceIn(0f, 1f)
                if (eyes > 0) {
                    drawPath(horns, color.copy(alpha = eyes), style = Stroke(16f, cap = StrokeCap.Round))
                    drawCircle(color, 14f * eyes, Offset(154f, -61f))
                    drawCircle(color, 14f * eyes, Offset(220f, -52f))
                }
            }
        }
    }
}
