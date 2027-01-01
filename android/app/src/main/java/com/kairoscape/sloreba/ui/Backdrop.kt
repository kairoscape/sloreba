package com.kairoscape.sloreba.ui

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.os.PowerManager
import androidx.compose.animation.Crossfade
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntSize
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext

private fun calm(context: Context): Boolean =
    !ValueAnimator.areAnimatorsEnabled() || (context.getSystemService(Context.POWER_SERVICE) as PowerManager).isPowerSaveMode

/**
 * The theme's background, and in the player the song's picture: in front of what stands still, behind what moves.
 * Things move only while they can be seen and music plays, and never when the phone saves power.
 */
@Composable
fun Backdrop(moves: Boolean, plays: Boolean, art: Art?, show: Show) {
    val look = LocalLook.current
    val name = look.scene
    val seconds = remember { mutableFloatStateOf(0f) }                    // for the picture to drift
    val picture = @Composable {
        Crossfade(if (!moves) null else art ?: show.takeIf { it.bare }, animationSpec = brisk(if (moves) 500 else 240), label = "picture") {
            if (it is Art) Picture(it, show) { seconds.floatValue }
            else if (it != null) Shell(show) { seconds.floatValue }
        }
    }
    if (name == null) {
        if (moves) Moving(DRIFT_MS, plays && !show.reading, art) { seconds.floatValue += it }
        Box(
            Modifier.fillMaxSize().drawWithCache {
                val base = Brush.verticalGradient(listOf(look.canvasTop, look.canvasLow))
                fun light(c: Color, x: Float, y: Float, r: Float) =
                    Brush.radialGradient(listOf(c, c.copy(alpha = 0f)), Offset(x * size.width, y * size.height), r * maxOf(size.width, size.height))
                val one = light(look.glow, .66f, .20f, .62f)
                val two = light(look.glowLow, .10f, 1f, .55f)
                onDrawBehind { drawRect(base); drawRect(one); drawRect(two) }
            },
        )
        picture()
        return
    }
    var size by remember { mutableStateOf(IntSize.Zero) }
    val dpr = LocalDensity.current.density
    val scene = remember(look.key) { Scene(name, look) }
    var still by remember { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(scene, size) {
        if (size != IntSize.Zero) still = withContext(Dispatchers.Default) { scene.still(size.width, size.height, dpr) }
    }
    val base = Brush.verticalGradient(listOf(look.canvasTop, look.canvasLow))
    Canvas(Modifier.fillMaxSize().onSizeChanged { size = it }) {
        still?.let { drawImage(it.asImageBitmap()) } ?: drawRect(base)
    }
    picture()
    if (!moves) return
    var tick by remember { mutableIntStateOf(0) }
    Moving(scene.frame, plays, scene, size) {
        if (size == IntSize.Zero) return@Moving
        scene.move(it, size.width / dpr, size.height / dpr)
        seconds.floatValue += it
        tick++
    }
    Canvas(Modifier.fillMaxSize()) {
        if (tick == 0) return@Canvas
        drawIntoCanvas { canvas ->
            val c = canvas.nativeCanvas
            c.save()
            c.scale(dpr, dpr)
            scene.draw(c)
            c.restore()
        }
    }
}

private const val DRIFT_MS = 100L                 // the picture drifts by a few pixels a second: more often nobody would see
private const val STOP_S = .7f                   // so long until everything stands still when the music stops

/**
 * Every so many milliseconds, while the app is in front: onStep, with the seconds since the last one. on: whether
 * it moves at all. It gets slower and stops, and then nothing is drawn any more.
 */
@Composable
private fun Moving(frame: Long, on: Boolean, vararg keys: Any?, onStep: (Float) -> Unit) {
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val step by rememberUpdatedState(onStep)
    val goes by rememberUpdatedState(on)
    val pace = remember { floatArrayOf(if (on) 1f else 0f) }
    LaunchedEffect(frame, *keys) {
        owner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            var before = withFrameNanos { it }
            var turn = 0
            step(0f)                                         // everything takes its place, also if it doesn't move yet
            while (true) {
                if (!goes && pace[0] <= 0f) {
                    snapshotFlow { goes }.first { it }
                    before = withFrameNanos { it }
                }
                if (turn++ % 60 == 0) while (calm(context)) delay(5000)
                delay(frame - 8)
                val at = withFrameNanos { it }
                val dt = ((at - before) / 1e9f).coerceAtMost(.2f)
                pace[0] = (pace[0] + (if (goes) dt else -dt) / STOP_S).coerceIn(0f, 1f)
                step(dt * pace[0])
                before = at
            }
        }
    }
}
