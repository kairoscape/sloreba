package com.kairoscape.sloreba.play

import android.content.Context
import android.media.AudioTrack
import android.os.Handler
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.RenderersFactory
import androidx.media3.exoplayer.audio.AudioOutput
import androidx.media3.exoplayer.audio.AudioOutputProvider
import androidx.media3.exoplayer.audio.AudioRendererEventListener
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.AudioTrackAudioOutput
import androidx.media3.exoplayer.audio.AudioTrackAudioOutputProvider
import androidx.media3.exoplayer.audio.DefaultAudioSink
import androidx.media3.exoplayer.audio.ForwardingAudioOutputProvider
import androidx.media3.exoplayer.audio.MediaCodecAudioRenderer
import androidx.media3.exoplayer.mediacodec.MediaCodecSelector
import androidx.media3.exoplayer.source.ProgressiveMediaSource
import androidx.media3.extractor.DefaultExtractorsFactory
import com.kairoscape.sloreba.sound.Sound
import com.kairoscape.sloreba.sound.SoundProcessor

/** ExoPlayer with only what a music player needs, and Sloreba's sound engine in it. */
@OptIn(UnstableApi::class)
fun songPlayer(context: Context, reserve: Reserve): ExoPlayer {
    val processor = SoundProcessor()
    val sink = DefaultAudioSink.Builder(context).setAudioProcessorChain(processor).setAudioOutputProvider(reserve).build()
    val renderers = RenderersFactory { handler, _, listener, _, _ ->
        arrayOf(SongRenderer(context, handler, listener, sink, processor))
    }
    val formats = DefaultExtractorsFactory().setConstantBitrateSeekingEnabled(true)
    return ExoPlayer.Builder(context, renderers)
        .setMediaSourceFactory(ProgressiveMediaSource.Factory(DefaultDataSource.Factory(context), formats))
        .setAudioAttributes(
            AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), true,
        )
        .setHandleAudioBecomingNoisy(true)                   // headphones pulled out: pause
        .setWakeMode(C.WAKE_MODE_LOCAL)
        .build()
}

@OptIn(UnstableApi::class)
private class SongRenderer(
    context: Context, handler: Handler, listener: AudioRendererEventListener, sink: AudioSink,
    private val processor: SoundProcessor,
) : MediaCodecAudioRenderer(context, MediaCodecSelector.DEFAULT, handler, listener, sink) {

    override fun renderToEndOfStream() {
        processor.last = true
        super.renderToEndOfStream()
    }

    /** How long the player may sleep. It counts in the song's time, which passes quicker when that is sped up. */
    override fun getDurationToProgressUs(positionUs: Long, elapsedRealtimeUs: Long, isOnBufferAvailableListenerRegistered: Boolean): Long =
        (super.getDurationToProgressUs(positionUs, elapsedRealtimeUs, isOnBufferAvailableListenerRegistered) /
            Sound.params.value.speed.coerceAtLeast(1f)).toLong()
}

/**
 * How much finished sound waits to be heard. Much of it lets the phone sleep longer and nothing can make the
 * music stutter; but a moved slider is heard only once it has played. So: a lot, and little while someone is
 * looking.
 */
@OptIn(UnstableApi::class)
class Reserve(context: Context) : ForwardingAudioOutputProvider(
    AudioTrackAudioOutputProvider.Builder(context).setAudioTrackBufferSizeProvider { least, _, _, frame, rate, _, _ ->
        maxOf(least.toLong(), minOf(rate.toLong() * frame * LARGE_MS / 1000, MOST)).toInt()
    }.build(),
) {
    @Volatile private var track: AudioTrack? = null
    @Volatile private var watched = false

    override fun getAudioOutput(config: AudioOutputProvider.OutputConfig): AudioOutput =
        super.getAudioOutput(config).also {
            track = (it as? AudioTrackAudioOutput)?.audioTrack
            fit()
        }

    fun watched(now: Boolean) {
        watched = now
        fit()
    }

    private fun fit() {
        val t = track ?: return
        try {                                                // it may just have been let go
            t.setBufferSizeInFrames(if (watched) t.sampleRate * SMALL_MS / 1000 else t.bufferCapacityInFrames)
        } catch (_: IllegalStateException) {
        }
    }

    private companion object {
        const val LARGE_MS = 1500
        const val SMALL_MS = 250
        const val MOST = 512L * 1024                         // bytes: older phones have no more than 1 MB for this
    }
}
