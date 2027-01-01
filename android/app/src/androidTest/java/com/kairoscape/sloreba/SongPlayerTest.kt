package com.kairoscape.sloreba

import android.net.Uri
import androidx.media3.common.MediaItem
import androidx.media3.common.Player
import androidx.media3.exoplayer.ExoPlayer
import androidx.test.platform.app.InstrumentationRegistry
import com.kairoscape.sloreba.play.Reserve
import com.kairoscape.sloreba.play.songPlayer
import com.kairoscape.sloreba.sound.Params
import com.kairoscape.sloreba.sound.Sound
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.PI
import kotlin.math.sin

/** The real player with real files: what happens when a song is over. */
class SongPlayerTest {
    private val app = InstrumentationRegistry.getInstrumentation()
    private val context = app.targetContext
    private lateinit var player: ExoPlayer

    private fun <T> main(what: () -> T): T {
        var answer: T? = null
        app.runOnMainSync { answer = what() }
        @Suppress("UNCHECKED_CAST")
        return answer as T
    }

    /** float: as some files and decoders have it. The player then converts it before the engine gets it. */
    private fun song(name: String, seconds: Float, float: Boolean = false): MediaItem {
        val frames = (44100 * seconds).toInt()
        val size = if (float) 8 else 4
        val b = ByteBuffer.allocate(44 + frames * size).order(ByteOrder.LITTLE_ENDIAN)
        b.put("RIFF".toByteArray()).putInt(36 + frames * size).put("WAVEfmt ".toByteArray()).putInt(16).putShort(if (float) 3 else 1).putShort(2)
            .putInt(44100).putInt(44100 * size).putShort(size.toShort()).putShort((size * 4).toShort()).put("data".toByteArray()).putInt(frames * size)
        for (i in 0 until frames) (sin(2 * PI * 440 * i / 44100) * .1f).toFloat().let {
            if (float) b.putFloat(it).putFloat(it) else b.putShort((it * 32767).toInt().toShort()).putShort((it * 32767).toInt().toShort())
        }
        return MediaItem.fromUri(Uri.fromFile(File(context.cacheDir, name).apply { writeBytes(b.array()) }))
    }

    private fun waitFor(ms: Long, what: () -> Boolean): Boolean {
        val end = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < end) {
            if (main(what)) return true
            Thread.sleep(50)
        }
        return false
    }

    @Before
    fun start() {
        player = main { songPlayer(context, Reserve(context).apply { watched(true) }) }      // as when someone looks at the app
    }

    @After
    fun stop() {
        main { player.release() }
        Sound.set(Params())
    }

    private fun play(sound: Params, vararg songs: MediaItem) = main {
        Sound.set(sound)
        player.setMediaItems(songs.toList())
        player.prepare()
        player.play()
    }

    private fun told() = main { "state ${player.playbackState}, playing ${player.isPlaying}, song ${player.currentMediaItemIndex}, at ${player.currentPosition} of ${player.duration}" }

    @Test
    fun theLastSongEnds() {
        for (sound in listOf(Params(), Params(speed = .85f, reverb = .4f, bass = 4 / 15f))) {
            play(sound, song("one.wav", 1.5f), song("two.wav", 1.5f))
            waitFor(10_000) { player.playbackState == Player.STATE_ENDED }.let { assertTrue("$sound: ${told()}", it) }
        }
    }

    @Test
    fun itStopsAfterThisSongAndGoesOnWithTheNext() {
        main { player.pauseAtEndOfMediaItems = true }
        play(Params(speed = .85f, reverb = .4f), song("one.wav", 1.5f), song("two.wav", 1.5f))
        waitFor(8000) { !player.playWhenReady }.let { assertTrue(told(), it) }
        assertEquals(0, main { player.currentMediaItemIndex })
        main {
            player.pauseAtEndOfMediaItems = false
            player.play()
        }
        waitFor(4000) { player.currentMediaItemIndex == 1 }.let { assertTrue(told(), it) }
        assertFalse(main { player.playbackState == Player.STATE_ENDED })
    }

    @Test
    fun aSongThatIsConvertedFirstEndsToo() {
        play(Params(speed = .85f, reverb = .4f), song("one.wav", 1.5f, float = true))
        waitFor(8000) { player.playbackState == Player.STATE_ENDED }.let { assertTrue(told(), it) }
    }

    /** The next song is already prepared by then. */
    @Test
    fun theLastSongEndsWhenRepeatingIsPutOffMeanwhile() {
        main { player.repeatMode = Player.REPEAT_MODE_ALL }
        play(Params(speed = .85f, reverb = .4f), song("one.wav", 3f))
        Thread.sleep(1200)
        main { player.repeatMode = Player.REPEAT_MODE_OFF }
        waitFor(9000) { player.playbackState == Player.STATE_ENDED }.let { assertTrue(told(), it) }
    }

    @Test
    fun itStopsAfterThisSongWhenAskedMeanwhile() {
        play(Params(speed = .85f, reverb = .4f), song("one.wav", 3f), song("two.wav", 1.5f))
        Thread.sleep(1200)
        main { player.pauseAtEndOfMediaItems = true }
        waitFor(9000) { !player.playWhenReady }.let { assertTrue(told(), it) }
        assertEquals(0, main { player.currentMediaItemIndex })
    }
}
