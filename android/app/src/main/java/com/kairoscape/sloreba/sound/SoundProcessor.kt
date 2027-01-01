package com.kairoscape.sloreba.sound

import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.AudioProcessor.AudioFormat
import androidx.media3.common.audio.AudioProcessor.StreamMetadata
import androidx.media3.common.audio.AudioProcessorChain
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import java.nio.ByteBuffer

/**
 * Puts the engine into the player. Speed and pitch are the engine's job and never the player's own: the player
 * would stop and start its sound for every change of them, and that is heard as a gap.
 *
 * Songs with the same format run into each other: what is still inside the engine at the end of one comes out
 * at the start of the next.
 */
@OptIn(UnstableApi::class)
class SoundProcessor(private val make: (Int) -> Engine? = Engine::of) : BaseAudioProcessor(), AudioProcessorChain {
    /** The player says this right before the last song ends: nothing follows, so the reverb may ring out. */
    @Volatile var last = false

    private var engine: Engine? = null
    private var set: Params? = null
    private val clock = Clock()
    private var next = AudioFormat.NOT_SET
    private var configured = false               // another song was announced
    private var ended = false
    private var rung = false                     // what was still inside has come out
    private var fed = 0L                         // frames of this song that went in
    private var made = 0L                        // frames that came out since it began

    override fun onConfigure(inputAudioFormat: AudioFormat): AudioFormat {
        if (inputAudioFormat.encoding != C.ENCODING_PCM_16BIT || inputAudioFormat.channelCount > 2) {
            next = AudioFormat.NOT_SET           // surround sound plays as it is
            return AudioFormat.NOT_SET
        }
        next = inputAudioFormat
        configured = true
        return AudioFormat(inputAudioFormat.sampleRate, 2, C.ENCODING_PCM_16BIT)
    }

    override fun queueInput(inputBuffer: ByteBuffer) {
        val channels = inputAudioFormat.channelCount
        val frames = minOf(inputBuffer.remaining() / (2 * channels), MOST)
        if (frames == 0) return
        val e = engine ?: return pass(inputBuffer, frames, channels)
        follow(e)
        val direct = if (inputBuffer.isDirect) inputBuffer else copy(inputBuffer, frames * 2 * channels)
        val ready = e.feed(direct, frames, channels)
        inputBuffer.position(inputBuffer.position() + frames * 2 * channels)
        fed += frames
        take(e, ready)
    }

    private fun follow(e: Engine) {
        val p = Sound.params.value
        if (p !== set) {
            set = p
            e.set(p)
        }
    }

    private fun take(e: Engine, ready: Int) {
        if (ready <= 0) return
        val out = replaceOutputBuffer(ready * 4)
        e.read(out, ready)
        out.limit(ready * 4)                     // the rest of it is older sound
        made += ready
        clock.note(made, (fed - e.inside).coerceAtLeast(0.0))
    }

    /** Without an engine: the song as it is, on two channels. */
    private fun pass(from: ByteBuffer, frames: Int, channels: Int) {
        val out = replaceOutputBuffer(frames * 4)
        repeat(frames) {
            val left = from.short
            out.putShort(left).putShort(if (channels == 2) from.short else left)
        }
        out.flip()
    }

    private var spare: ByteBuffer? = null

    private fun copy(from: ByteBuffer, bytes: Int): ByteBuffer {
        val b = spare?.takeIf { it.capacity() >= bytes } ?: ByteBuffer.allocateDirect(maxOf(bytes, 16384)).also { spare = it }
        b.clear()
        b.put(from.duplicate().apply { limit(position() + bytes) })
        b.flip()
        return b
    }

    override fun onQueueEndOfStream() {
        val e = engine
        ended = true
        // With another step before this one the player says it again and again, until nothing comes out any more.
        if (e == null || fed == 0L || rung) return
        follow(e)
        when {
            last -> take(e, e.finish(RING_OUT))
            configured && next.sampleRate != e.sampleRate -> take(e, e.finish(SHORT_RING))
            else -> return
        }
        rung = true
    }

    override fun onFlush(streamMetadata: StreamMetadata) {
        val format = inputAudioFormat
        if (format == AudioFormat.NOT_SET) {     // surround sound: the engine rests, and its clock must not count this song
            onReset()
            return
        }
        if (engine?.sampleRate != format.sampleRate) {
            engine?.release()
            engine = make(format.sampleRate)
            set = null
        } else if (!ended || last) {             // a jump, not the next song
            engine?.reset()
        }
        engine?.let(::follow)
        ended = false
        rung = false
        configured = false
        last = false
        fed = 0
        made = 0
        clock.clear()
    }

    override fun onReset() {
        engine?.release()
        engine = null
        set = null
        spare = null
    }

    // --- what the player wants to know ------------------------------------------------------
    override fun getAudioProcessors(): Array<AudioProcessor> = arrayOf(this)
    override fun applyPlaybackParameters(playbackParameters: PlaybackParameters) = PlaybackParameters.DEFAULT
    override fun applySkipSilenceEnabled(skipSilenceEnabled: Boolean) = false
    override fun getSkippedOutputFrameCount() = 0L

    override fun getMediaDuration(playoutDuration: Long): Long {
        val rate = engine?.sampleRate ?: return playoutDuration
        return (clock.songAt(playoutDuration * rate / 1e6) * 1e6 / rate).toLong()
    }

    private companion object {
        const val MOST = 4096                    // frames at a time, so that no step takes long
        const val RING_OUT = 2.5f
        const val SHORT_RING = .3f
    }
}
