package com.kairoscape.sloreba.play

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.annotation.OptIn
import androidx.media3.common.util.BitmapLoader
import androidx.media3.common.util.UnstableApi
import com.google.common.util.concurrent.ListenableFuture
import com.google.common.util.concurrent.MoreExecutors
import com.kairoscape.sloreba.library.coverOf
import java.io.IOException
import java.util.concurrent.Callable
import java.util.concurrent.Executors

/**
 * Covers for the lock screen. Each from its own song: Android's pictures go by album, and to it all songs of
 * one download folder are the same album.
 */
@OptIn(UnstableApi::class)
class Covers(private val context: Context) : BitmapLoader {
    private val thread = Executors.newSingleThreadExecutor()
    private val work = MoreExecutors.listeningDecorator(thread)

    override fun supportsMimeType(mimeType: String) = mimeType.startsWith("image/")
    override fun decodeBitmap(data: ByteArray): ListenableFuture<Bitmap> =
        work.submit(Callable { BitmapFactory.decodeByteArray(data, 0, data.size) ?: throw IOException("not a picture") })
    override fun loadBitmap(uri: Uri): ListenableFuture<Bitmap> =
        work.submit(Callable { coverOf(context, uri) ?: throw IOException("no cover") })

    fun release() = thread.shutdown()
}
