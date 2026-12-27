package com.kairoscape.sloreba.ui

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapShader
import android.graphics.ComposeShader
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.PorterDuff
import android.graphics.Shader
import android.net.Uri
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.systemBarsIgnoringVisibility
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.library.pictureFor
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.sin

private const val ANOTHER_S = 60                 // seconds until the next picture, if they change by themselves
private const val STEPS = 32                       // of the curve along which it dissolves
private const val TALL = 1.5f                    // a cover is square: taller than this too much of it is cut off

/** What there is to see of a song. own: its cover; otherwise a picture from the owner's folder. */
class Art(val song: Long, val own: Boolean, val turn: Int, val image: Bitmap) {
    /** How bright its bright parts are, and its dark ones, from 0 to 1. */
    val brightest: Float
    val darkest: Float
    val middle: Float

    init {
        val small = Bitmap.createScaledBitmap(image, 24, 24, true)
        val a = IntArray(24 * 24).also { small.getPixels(it, 0, 24, 0, 0, 24, 24) }
        val levels = a.map { Color(it).luminance() }.sorted()
        brightest = levels[levels.size * 92 / 100]
        darkest = levels[levels.size * 8 / 100]
        middle = levels[levels.size / 2]
    }
}

/** What the player tells the picture behind it: whether it rests, and where its words begin. */
class Show {
    var quiet by mutableStateOf(false)
    var controls by mutableStateOf(Offset.Unspecified)
    var alone by mutableStateOf(Offset.Unspecified)
}

/** The picture for the song that plays; the last one stays until the next is there. */
@Composable
fun rememberArt(model: AppModel, open: Boolean): Art? {
    val context = LocalContext.current
    val now by model.now.collectAsStateWithLifecycle()
    val songs by model.songs.collectAsStateWithLifecycle()
    val folder by Pictures.folder.collectAsState()
    val change by Pictures.change.collectAsState()
    val playing by rememberUpdatedState(now?.playing == true)
    val owner = LocalLifecycleOwner.current
    val id = now?.id
    val song = remember(songs, id) { songs?.firstOrNull { it.id == id } }
    var art by remember { mutableStateOf<Art?>(null) }
    LaunchedEffect(open, song, folder?.all, folder?.tree, change) {
        if (!open || song == null) return@LaunchedEffect
        val all = folder?.all
        owner.repeatOnLifecycle(Lifecycle.State.STARTED) {
            var turn = art?.takeIf { it.song == song.id }?.turn ?: 0
            val mine = own(context, song, art)
            if (mine == null && folder != null && all == null) return@repeatOnLifecycle       // still looking what is in it
            art = mine ?: fromFolder(context, song, turn, all.orEmpty())
            while (change && art?.own == false && all.orEmpty().size > 1) {
                var left = ANOTHER_S
                while (left > 0) {
                    delay(1000)
                    if (playing) left--
                }
                art = fromFolder(context, song, ++turn, all.orEmpty()) ?: art
            }
        }
    }
    return art
}

private suspend fun own(context: Context, song: Song, now: Art?): Art? =
    if (now?.song == song.id && now.own) now
    else withContext(Dispatchers.IO) { coverOf(context, song.uri)?.let { Art(song.id, true, 0, plain(it)) } }

private suspend fun fromFolder(context: Context, song: Song, turn: Int, all: List<Uri>): Art? {
    val names = all.map { it.toString() }
    return withContext(Dispatchers.IO) {
        for (t in turn until turn + minOf(all.size, 5)) {                 // some may be broken or gone
            val image = Pictures.open(context, all[pictureFor(song.id, t, names)]) ?: continue
            return@withContext Art(song.id, false, t, plain(image))
        }
        null
    }
}

/** One whose pixels can be read. */
private fun plain(image: Bitmap): Bitmap = if (image.config == Bitmap.Config.HARDWARE) image.copy(Bitmap.Config.ARGB_8888, false) else image

/**
 * How much of a picture may be seen behind words, from 0 to 1, so that they can still be read: words this bright
 * (0 to 1), on a background this bright, with a picture whose parts are up to (or down to) this bright.
 */
fun share(words: Float, background: Float, picture: Float, contrast: Float): Float {
    fun seen(v: Float) = v.coerceIn(0f, 1f).pow(1 / 2.2f)                 // colours are mixed as the eye sees them
    val dark = words > background
    val limit = if (dark) (words + .05f) / contrast - .05f else (words + .05f) * contrast - .05f
    val from = seen(background)
    val to = seen(picture)
    if (if (dark) to <= seen(limit) else to >= seen(limit)) return 1f     // reads well on the picture itself
    if (from == to) return 0f
    return ((seen(limit) - from) / (to - from)).coerceIn(0f, 1f)
}

/** From 0 to 1 between these two places, without a corner at either. */
private fun soft(v: Float, from: Float, to: Float): Float = ((v - from) / (to - from)).coerceIn(0f, 1f).let { it * it * (3 - 2 * it) }

/**
 * The picture, dissolving into the theme where the player's words begin. While the player rests, one from the
 * folder opens to the whole screen. It drifts a little; seconds says how long it has.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Picture(art: Art, show: Show, seconds: () -> Float) {
    val look = LocalLook.current
    val quiet = show.quiet && show.alone != Offset.Unspecified
    val words = if (quiet) show.alone else show.controls
    if (words == Offset.Unspecified) return
    val ms = if (quiet) 900 else 380
    val x by animateFloatAsState(words.x, tween(ms), label = "x")
    val y by animateFloatAsState(words.y, tween(ms), label = "y")
    val rest by animateFloatAsState(if (quiet) 1f else 0f, tween(ms), label = "rest")
    val whole by animateFloatAsState(if (quiet && !art.own) 1f else 0f, tween(ms), label = "whole")
    val behind = remember(art, look) {
        fun k(contrast: Float) = share(look.muted.luminance(), look.canvasLow.luminance(), if (look.isLight) art.darkest else art.brightest, contrast)
        // Icons, words, and all the rest: a white picture would dazzle in the dark.
        floatArrayOf(k(3f), k(4.5f), if (look.isLight) 1f else 1f - .28f * ((art.middle - .25f) / .5f).coerceIn(0f, 1f))
    }
    val bar = with(LocalDensity.current) { WindowInsets.systemBarsIgnoringVisibility.getTop(this) + 56.dp.toPx() }      // the buttons at the top
    val paint = remember { Paint(Paint.FILTER_BITMAP_FLAG or Paint.DITHER_FLAG) }
    val tiles = remember(art) { BitmapShader(art.image, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP) }
    val matrix = remember { Matrix() }
    Canvas(Modifier.fillMaxSize()) {
        val aside = size.width > size.height                              // the phone lies on its side: picture left, words right
        val far = 72.dp.toPx()
        val edge = if (aside) x else y
        val full = if (aside) 0f else whole
        var long = edge + far
        if (art.own && !aside) long = minOf(long, size.width * (TALL + .2f * rest))
        if (!aside) long += (size.height - long) * full
        val w = if (aside) long else size.width
        val h = if (aside) size.height else long

        // a little larger than its place, and never the same part of it for long
        val t = seconds()
        val room = if (art.own) .03f else .055f
        val zoom = 1f + room * (1.6f + .8f * sin(t * .13f))
        val scale = max(w / art.image.width, h / art.image.height) * zoom
        matrix.setScale(scale, scale)
        matrix.postTranslate(
            (w - art.image.width * scale) / 2 + w * room * .38f * sin(t * .09f),
            (h - art.image.height * scale) / 2 + h * room * .38f * cos(t * .07f),
        )
        tiles.setLocalMatrix(matrix)

        // how much of it is there, from its beginning to its end
        val at = FloatArray(STEPS + 1) { it / STEPS.toFloat() }
        val colors = IntArray(STEPS + 1) {
            val d = at[it] * long
            val melts = 1 - (1 - full) * soft(at[it], if (aside) .55f else .42f, 1f)
            val words = 1 - (1 - minOf(behind[1], .6f)) * soft(d, edge - 170.dp.toPx(), edge - 6.dp.toPx())
            val buttons = if (aside) 1f else 1 - (1 - behind[0]) * (1 - rest) * (1 - soft(d, bar * .7f, bar * 2.3f))
            (behind[2] * melts * words * buttons * 255).toInt().coerceIn(0, 255) shl 24
        }
        val fade = if (aside) LinearGradient(0f, 0f, long, 0f, colors, at, Shader.TileMode.CLAMP)
        else LinearGradient(0f, 0f, 0f, long, colors, at, Shader.TileMode.CLAMP)
        paint.shader = ComposeShader(tiles, fade, PorterDuff.Mode.DST_IN)
        drawIntoCanvas { it.nativeCanvas.drawRect(0f, 0f, w, h, paint) }
        if (aside) {                                                      // there the button lies on the middle of the picture
            val veil = (1 - behind[0]) * (1 - rest)
            fun c(k: Float) = look.canvasTop.copy(alpha = veil * k)
            drawRect(Brush.verticalGradient(0f to c(1f), .45f to c(.85f), 1f to c(0f), endY = bar * 1.8f), size = Size(w, bar * 1.8f))
        }
    }
}
