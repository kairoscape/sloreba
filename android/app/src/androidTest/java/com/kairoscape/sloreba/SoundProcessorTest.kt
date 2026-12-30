package com.kairoscape.sloreba

import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.util.UnstableApi
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.kairoscape.sloreba.sound.Params
import com.kairoscape.sloreba.sound.Sound
import com.kairoscape.sloreba.sound.SoundProcessor
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.sin

/** The way from the player through the engine and back, with a tone: it must come out whole, smooth and as long as it should be. */
@OptIn(UnstableApi::class)
@RunWith(AndroidJUnit4::class)
class SoundProcessorTest {
    private val rate = 44100
    private val portions = intArrayOf(1152, 700, 2304, 4096, 9000, 64, 1152)       // as uneven as decoders are

    @After fun back() = Sound.set(Params())

    private fun tone(frames: Int): ByteBuffer = ByteBuffer.allocateDirect(frames * 4).order(ByteOrder.nativeOrder()).apply {
        for (i in 0 until frames) repeat(2) { putShort((sin(2 * PI * 220 * i / rate) * 13000).toInt().toShort()) }
        flip()
    }

    /** settings: what is set at which second. Returns the left side of what comes out. */
    private fun play(seconds: Int, settings: List<Pair<Int, Params>>): ShortArray {
        val song = tone(seconds * rate)
        val out = ArrayList<Short>(seconds * rate * 2)
        val processor = SoundProcessor()
        Sound.set(settings[0].second)
        processor.configure(AudioProcessor.AudioFormat(rate, 2, C.ENCODING_PCM_16BIT))
        processor.flush(AudioProcessor.StreamMetadata.DEFAULT)
        fun take() {
            val b = processor.output
            while (b.remaining() >= 4) {
                out += b.short
                b.short
            }
        }
        val end = song.limit()
        var turn = 0
        while (song.position() < end) {
            val second = song.position() / 4 / rate
            settings.lastOrNull { it.first <= second }?.let { if (it.second !== Sound.params.value) Sound.set(it.second) }
            song.limit(minOf(end, song.position() + portions[turn++ % portions.size] * 4))
            while (song.hasRemaining()) {
                processor.queueInput(song)
                take()
            }
            song.limit(end)
        }
        processor.last = true
        processor.queueEndOfStream()
        take()
        processor.reset()
        return out.toShortArray()
    }

    private fun smooth(name: String, sound: ShortArray) {
        val most = (1 until sound.size).maxOf { abs(sound[it] - sound[it - 1]) }
        assertTrue("$name: a jump of $most", most < 1400)
    }

    @Test fun asItIs() {
        val sound = play(3, listOf(0 to Params()))
        assertEquals(3f, sound.size / rate.toFloat(), .02f)
        smooth("no effects", sound)
    }

    /** On a phone where the engine doesn't load, songs still play: on both sides, and not a sample is lost. */
    @Test fun withoutAnEngine() {
        val song = ByteBuffer.allocateDirect(10000 * 2).order(ByteOrder.nativeOrder())
        for (i in 0 until 10000) song.putShort((i - 5000).toShort())
        song.flip()
        val processor = SoundProcessor { null }
        processor.configure(AudioProcessor.AudioFormat(rate, 1, C.ENCODING_PCM_16BIT))
        processor.flush(AudioProcessor.StreamMetadata.DEFAULT)
        var at = 0
        while (song.hasRemaining()) {
            processor.queueInput(song)
            val b = processor.output
            while (b.hasRemaining()) {
                assertEquals((at - 5000).toShort(), b.short)
                assertEquals((at++ - 5000).toShort(), b.short)
            }
        }
        processor.queueEndOfStream()
        assertEquals(10000, at)
        assertTrue(processor.isEnded)
    }

    @Test fun slowedKeepingThePitch() {
        val sound = play(6, listOf(0 to Params(speed = .75f)))
        assertEquals(8f, sound.size / rate.toFloat(), .05f)
        smooth("slowed", sound)
    }

    @Test fun vinyl() {
        val sound = play(6, listOf(0 to Params(speed = .8f, keepPitch = false)))
        assertEquals(7.5f, sound.size / rate.toFloat(), .05f)
        smooth("vinyl", sound)
    }

    @Test fun pitchMovedWhileItPlays() {
        val steps = listOf(0f, 1f, 3f, 5f, 2f, 0f, -1f, -3f, -7f, -2f, 0f, 0f)
        val sound = play(steps.size, steps.mapIndexed { i, pitch -> i to Params(pitch = pitch) })
        assertEquals(steps.size.toFloat(), sound.size / rate.toFloat(), .05f)
        smooth("pitch", sound)
    }

    @Test fun pitchMovedWhileSlowed() {
        val steps = listOf(0f, -1f, -2f, -3f, 2f, 5f, 0f)
        val sound = play(steps.size, steps.mapIndexed { i, pitch -> i to Params(speed = .75f, pitch = pitch, bass = .1f) })
        assertEquals(steps.size / .75f, sound.size / rate.toFloat(), .08f)
        smooth("pitch and slowed", sound)
    }
}
