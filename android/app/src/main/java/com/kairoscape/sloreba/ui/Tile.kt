package com.kairoscape.sloreba.ui

import android.content.Context
import android.graphics.Bitmap
import android.net.Uri
import android.util.LruCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.kairoscape.sloreba.library.coverOf
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext

private const val WIDE = 144                     // pixels

/** Small covers for lists. Songs without one are remembered too, so that nobody looks for it again. */
private object Small {
    private val known = LruCache<Uri, ImageBitmap>(150)
    private val none = LruCache<Uri, Boolean>(4000)
    private val few = Semaphore(3)                           // more at a time only makes scrolling stutter

    fun now(song: Uri): ImageBitmap? = known[song]
    suspend fun of(context: Context, song: Uri, moving: Boolean): ImageBitmap? = known[song] ?: if (none[song] != null) null else {
        if (moving) delay(60)                                // it may be gone again: someone scrolls by
        withContext(Dispatchers.IO) {
            few.withPermit {
                val image = coverOf(context, song, WIDE)?.let { if (it.width > WIDE * 2) Bitmap.createScaledBitmap(it, WIDE, WIDE * it.height / it.width, true) else it }
                image?.prepareToDraw()
                image?.asImageBitmap().also { if (it != null) known.put(song, it) else none.put(song, true) }
            }
        }
    }
}

/** Whether the list a cover is in moves just now. */
val LocalMoving = staticCompositionLocalOf { { false } }

/** The song's cover, or a note in the theme's colours. */
@Composable
fun Tile(song: Uri?, size: Dp, modifier: Modifier = Modifier) {
    val look = LocalLook.current
    val context = LocalContext.current
    val moving = LocalMoving.current
    val image by produceState(song?.let(Small::now), song) { value = song?.let { Small.of(context, it, moving()) } }
    Box(
        modifier.size(size).clip(RoundedCornerShape(size * .24f))
            .then(
                if (!look.plain) Modifier.background(Brush.linearGradient(listOf(look.accentFar.copy(alpha = .26f), look.accent.copy(alpha = .12f))))
                else if (image == null) Modifier.border(1.dp, look.off, RoundedCornerShape(size * .24f)) else Modifier,
            ),
        Alignment.Center,
    ) {
        val i = image
        if (i != null) Image(i, null, Modifier.size(size), contentScale = ContentScale.Crop)
        else Line(Icon.Note, look.accent.copy(alpha = .8f), (size * .46f).coerceAtLeast(16.dp))
    }
}
