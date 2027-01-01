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
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.systemBarsIgnoringVisibility
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.ClipOp
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipPath
import androidx.compose.ui.graphics.drawscope.drawIntoCanvas
import androidx.compose.ui.graphics.luminance
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.imageResource
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.round
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.repeatOnLifecycle
import com.kairoscape.sloreba.AppModel
import com.kairoscape.sloreba.R
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.library.pictureFor
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

private const val AROUND = .5f                  // how bright the picture is outside the ring
private const val DIM = .16f                     // the snail behind the words of a song
private const val SHELL = 250f                   // in the snail's picture: how large its shell is, and where its middle
private const val SHELL_X = 487f
private const val SHELL_Y = 500f
private const val ANOTHER_S = 60                 // seconds until the next picture, if they change by themselves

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

/** Where the ring around the song is, as the background sees it. */
data class Lens(val at: Offset, val radius: Float)

/** What the player tells the picture behind it: whether it rests, and where its ring is just now. */
class Show {
    var quiet by mutableStateOf(false)
    var lens by mutableStateOf<Lens?>(null)

    /** Words were just given to the song: show them. */
    var added = false

    /** Its words are shown, over all of the picture. */
    var reading by mutableStateOf(false)

    /** The song has no picture, neither its own nor one from the folder. */
    var bare by mutableStateOf(false)
}

/** The picture for the song that plays; the last one stays until the next is there. */
@Composable
fun rememberArt(model: AppModel, open: Boolean, show: Show): Art? {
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
            show.bare = art == null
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

/** 1 while the words of the song are shown. */
@Composable
private fun reading(show: Show): State<Float> = animateFloatAsState(if (show.reading) 1f else 0f, brisk(280), label = "reading")

/** 1 while the player rests, 0 with its controls. */
@Composable
private fun resting(show: Show): State<Float> = animateFloatAsState(if (show.quiet) 1f else 0f, brisk(if (show.quiet) 460 else 240), label = "rest")

/**
 * The song's picture on the whole screen, with the player's ring as a lens on it: bright inside, darker around it, and
 * gone behind the buttons. While the player rests all of it is bright. It drifts a little; seconds says how long
 * it has.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun Picture(art: Art, show: Show, seconds: () -> Float) {
    val look = LocalLook.current
    val resting = resting(show)
    val reading = reading(show)
    val behind = remember(art, look) {
        fun k(contrast: Float) = share(look.muted.luminance(), look.canvasLow.luminance(), if (look.isLight) art.darkest else art.brightest, contrast)
        // Icons, words, and all the rest: a white picture would dazzle in the dark.
        floatArrayOf(k(3f), k(4.5f), if (look.isLight) 1f else 1f - .28f * ((art.middle - .25f) / .5f).coerceIn(0f, 1f))
    }
    val bar = with(LocalDensity.current) { WindowInsets.systemBarsIgnoringVisibility.getTop(this) + 56.dp.toPx() }      // the buttons at the top
    val paint = remember { Paint(Paint.FILTER_BITMAP_FLAG or Paint.DITHER_FLAG or Paint.ANTI_ALIAS_FLAG) }
    val tiles = remember(art) { BitmapShader(art.image, Shader.TileMode.MIRROR, Shader.TileMode.MIRROR) }
    val matrix = remember { Matrix() }
    val fading = remember(art, look) { Fading(tiles) }
    Canvas(Modifier.fillMaxSize()) {
        val (at, radius) = show.lens ?: return@Canvas               // read here, so that it keeps up with the ring
        val (x, y) = at
        val rest = resting.value
        val read = reading.value
        val aside = size.width > size.height                              // the phone lies on its side: ring left, words right
        // A cover is square, and its middle is in the ring. One from the folder fills the screen.
        val high = if (art.own && !aside) maxOf(2 * y, size.width * 1.25f) else size.height
        val middle = if (art.own && !aside) y else size.height / 2

        // a little larger than its place, and never the same part of it for long
        val t = seconds()
        val room = if (art.own) .03f else .055f
        val scale = max(size.width / art.image.width, high / art.image.height) * (1f + room * (1.6f + .8f * sin(t * .13f)))
        matrix.setScale(scale, scale)
        matrix.postTranslate(
            (size.width - art.image.width * scale) / 2 + size.width * room * .38f * sin(t * .09f),
            middle - art.image.height * scale / 2 + high * room * .38f * cos(t * .07f),
        )
        tiles.setLocalMatrix(matrix)

        fading.fit(size, show.lens, rest, read, bar) {
            val around = behind[2] * (AROUND + (1 - AROUND) * rest)
            val icons = around * (rest + (1 - rest) * minOf(1f, behind[0]))
            val words = minOf(around, behind[1] * .55f)
            val stops = if (aside) listOf(0f to icons, bar * 2 to minOf(around, behind[1]), size.height to minOf(around, behind[1]))
            else listOf(
                0f to icons, bar * .8f to icons, minOf(bar * 1.9f, y) to around, y + radius * .55f to around, y + radius * 1.12f to words,
                minOf(size.height, middle + high / 2) to if (art.own) 0f else words,
            )
            LinearGradient(
                0f, 0f, 0f, size.height, stops.map { ((it.second + (words - it.second) * read) * 255).toInt().coerceIn(0, 255) shl 24 }.toIntArray(),
                stops.map { (it.first / size.height).coerceIn(0f, 1f) }.toFloatArray(), Shader.TileMode.CLAMP,
            )
        }
        drawIntoCanvas {
            paint.shader = fading.shader
            it.nativeCanvas.drawRect(0f, 0f, size.width, size.height, paint)
            paint.shader = tiles
            paint.alpha = (behind[2] * (1 - read) * 255).toInt()
            it.nativeCanvas.drawCircle(x, y, radius, paint)
            paint.alpha = 255
        }
        drawCircle(look.text.copy(alpha = .3f * (1 - read)), radius, at, style = Stroke(1.dp.toPx()))
    }
}

/** How the picture fades towards the words. Made anew only when something about it changed, not for every step of the drift. */
private class Fading(private val tiles: Shader) {
    private var size = Size.Unspecified
    private var lens: Lens? = null
    private var rest = -1f
    private var read = -1f
    private var bar = -1f
    var shader: Shader = tiles
        private set

    fun fit(size: Size, lens: Lens?, rest: Float, read: Float, bar: Float, make: () -> Shader) {
        if (size == this.size && lens == this.lens && rest == this.rest && read == this.read && bar == this.bar) return
        this.size = size; this.lens = lens; this.rest = rest; this.read = read; this.bar = bar
        shader = ComposeShader(tiles, make(), PorterDuff.Mode.DST_IN)
    }
}

/** For a song without a picture: a snail as large as the screen, its shell in the ring. It breathes, slowly. */
@Composable
fun Shell(show: Show, seconds: () -> Float) {
    val look = LocalLook.current
    val resting = resting(show)
    val reading = reading(show)
    val image = ImageBitmap.imageResource(R.drawable.snail_shell)
    val tint = remember(look) { ColorFilter.tint(look.text) }
    val window = remember { Path() }
    Canvas(Modifier.fillMaxSize()) {
        val (at, radius) = show.lens ?: return@Canvas
        val scale = radius * (.82f + .02f * sin(seconds() * .5f)) / SHELL
        val corner = at - Offset(SHELL_X, SHELL_Y) * scale
        val whole = IntSize((image.width * scale).roundToInt(), (image.height * scale).roundToInt())
        fun snail(alpha: Float) = drawImage(image, dstOffset = corner.round(), dstSize = whole, alpha = alpha, colorFilter = tint, filterQuality = FilterQuality.Medium)
        window.rewind()
        window.addOval(Rect(at, radius))
        clipPath(window, ClipOp.Difference) { snail((.45f + .4f * resting.value) * (1 - reading.value) + DIM * reading.value) }
        clipPath(window) { snail(1f - (1 - DIM) * reading.value) }
    }
}
