package com.kairoscape.sloreba.library

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.util.LruCache
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.nio.ByteOrder
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.sqrt

/**
 * The shape of a song. Reading all of it would cost as much as playing it, so this only listens in at a few
 * dozen places, once: after that the shape is kept.
 */
class Waves(private val context: Context) {
    private val folder = File(context.cacheDir, "waves")
    private val known = LruCache<Long, FloatArray>(24)
    private val one = Mutex()

    suspend fun of(song: Song): FloatArray? {
        known[song.id]?.let { return it }
        return withContext(Dispatchers.IO) {
            one.withLock {
                val file = File(folder, "${song.id}-${song.added}")
                val wave = read(file) ?: listen(song)?.also { write(file, it) }
                wave?.also { known.put(song.id, it) }
            }
        }
    }

    private fun read(file: File): FloatArray? = try {
        if (file.length() == PLACES.toLong()) file.readBytes().let { b -> FloatArray(PLACES) { (b[it].toInt() and 255) / 255f } } else null
    } catch (_: java.io.IOException) {
        null
    }

    private fun write(file: File, wave: FloatArray) {
        try {
            folder.mkdirs()
            file.writeBytes(ByteArray(PLACES) { (wave[it] * 255).toInt().toByte() })
        } catch (_: java.io.IOException) {                   // no room: it is found again next time
        }
    }

    private suspend fun listen(song: Song): FloatArray? {
        val from = MediaExtractor()
        var codec: MediaCodec? = null
        try {
            from.setDataSource(context, song.uri, null)
            val track = (0 until from.trackCount).firstOrNull {
                from.getTrackFormat(it).getString(MediaFormat.KEY_MIME).orEmpty().startsWith("audio/")
            } ?: return null
            from.selectTrack(track)
            val format = from.getTrackFormat(track)
            val length = if (format.containsKey(MediaFormat.KEY_DURATION)) format.getLong(MediaFormat.KEY_DURATION) else (song.seconds * 1e6).toLong()
            if (length <= 0) return null
            codec = MediaCodec.createDecoderByType(format.getString(MediaFormat.KEY_MIME)!!)
            codec.configure(format, null, null, 0)
            codec.start()
            val wave = FloatArray(PLACES)
            for (i in 0 until PLACES) {
                currentCoroutineContext().ensureActive()     // another song was chosen meanwhile
                from.seekTo(length * (2 * i + 1) / (2 * PLACES), MediaExtractor.SEEK_TO_CLOSEST_SYNC)
                wave[i] = loudness(from, codec)
                codec.flush()
            }
            val most = wave.max()
            if (most <= 0f) return null
            for (i in wave.indices) wave[i] /= most
            return wave
        } catch (e: CancellationException) {
            throw e
        } catch (_: java.io.IOException) {
            return null
        } catch (_: RuntimeException) {                      // decoders differ from phone to phone, and so do their complaints
            return null
        } finally {
            from.release()
            codec?.release()
        }
    }

    /** Of the next few parts of the song. The first one is left out: decoders start with half a sound. */
    private fun loudness(from: MediaExtractor, codec: MediaCodec): Float {
        val info = MediaCodec.BufferInfo()
        var sum = 0.0
        var count = 0
        var given = 0
        var got = 0
        var waited = 0
        while (got < PARTS && waited < 12) {
            if (given < PARTS + 2) {
                val slot = codec.dequeueInputBuffer(2000)
                if (slot >= 0) {
                    val size = from.readSampleData(codec.getInputBuffer(slot)!!, 0)
                    if (size < 0) {
                        codec.queueInputBuffer(slot, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM)
                        given = Int.MAX_VALUE
                    } else {
                        codec.queueInputBuffer(slot, 0, size, from.sampleTime, 0)
                        from.advance()
                        given++
                    }
                }
            }
            val slot = codec.dequeueOutputBuffer(info, 5000)
            if (slot == MediaCodec.INFO_TRY_AGAIN_LATER) waited++
            if (slot < 0) continue
            if (info.size > 0 && ++got > 1) {
                val x = codec.getOutputBuffer(slot)!!.order(ByteOrder.nativeOrder()).asShortBuffer()
                val stereo = codec.outputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT).coerceAtLeast(1)
                var i = 0
                while (i + stereo <= x.limit()) {
                    var peak = 0
                    for (c in 0 until stereo) peak = max(peak, abs(x[i + c].toInt()))
                    sum += (peak / 32768.0) * (peak / 32768.0)
                    count++
                    i += stereo
                }
            }
            codec.releaseOutputBuffer(slot, false)
            if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) break
        }
        return if (count == 0) 0f else sqrt(sum / count).toFloat()
    }

    private companion object {
        const val PLACES = 96
        const val PARTS = 4
    }
}
