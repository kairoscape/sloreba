package com.kairoscape.sloreba.ui

import android.animation.ValueAnimator
import android.content.Context
import android.graphics.Bitmap
import android.os.PowerManager
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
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
import kotlinx.coroutines.withContext

private fun calm(context: Context): Boolean =
    !ValueAnimator.areAnimatorsEnabled() || (context.getSystemService(Context.POWER_SERVICE) as PowerManager).isPowerSaveMode

/** The theme's background. Things move in it only while it can be seen, and never when the phone saves power. */
@Composable
fun Backdrop(moves: Boolean) {
    val look = LocalLook.current
    val name = look.scene
    if (name == null) {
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
    if (!moves) return
    val context = LocalContext.current
    val owner = LocalLifecycleOwner.current
    var tick by remember { mutableIntStateOf(0) }
    LaunchedEffect(scene, size) {
        if (size == IntSize.Zero) return@LaunchedEffect
        owner.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            var before = withFrameNanos { it }
            var turn = 0
            while (true) {
                if (turn++ % 60 == 0) while (calm(context)) delay(5000)
                delay(scene.frame - 8)
                val at = withFrameNanos { it }
                scene.move(((at - before) / 1e9f).coerceAtMost(.2f), size.width / dpr, size.height / dpr)
                before = at
                tick++
            }
        }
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
