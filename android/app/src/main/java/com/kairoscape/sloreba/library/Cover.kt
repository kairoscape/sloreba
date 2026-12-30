package com.kairoscape.sloreba.library

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.util.Size
import java.io.IOException

private const val WIDTH = 800                     // pixels

/** The song's own cover, if it has one. Takes a moment: not for the main thread. */
fun coverOf(context: Context, song: Uri, width: Int = WIDTH): Bitmap? = try {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) context.contentResolver.loadThumbnail(song, Size(width, width), null)
    else context.contentResolver.openInputStream(Uri.withAppendedPath(song, "albumart")).use(BitmapFactory::decodeStream)
} catch (_: IOException) {                       // there is none
    null
} catch (_: RuntimeException) {                  // each maker's Android has its own way to say no
    null
} catch (_: OutOfMemoryError) {
    null
}
