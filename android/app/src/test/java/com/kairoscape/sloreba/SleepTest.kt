package com.kairoscape.sloreba

import com.kairoscape.sloreba.library.spoken
import com.kairoscape.sloreba.play.Sleep
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SleepTest {
    private var now = 0L
    private val timer = Sleep.Timer.Minutes(15) { now }

    @Test
    fun `the time passes only while music plays`() {
        now = 5 * 60_000L
        assertEquals("in 15 min", Sleep.left(timer))
        timer.run()
        now += 4 * 60_000L
        timer.rest()
        now += 60 * 60_000L                                  // paused for an hour
        assertEquals(11 * 60_000L, timer.leftMs)
        timer.run()
        now += 10 * 60_000L + 1
        assertEquals("in 1 min", Sleep.left(timer))
        now += 60 * 60_000L
        assertEquals(0L, timer.leftMs)
    }

    @Test
    fun `said in words`() {
        assertNull(Sleep.left(null))
        assertEquals("after this song", Sleep.left(Sleep.Timer.Song()))
    }

    @Test
    fun `voice messages are no songs, and music is`() {
        for (f in listOf("Recordings", "Recordings/Calls", "WhatsApp/Media/WhatsApp Voice Notes/202601", "MIUI/sound_recorder/call_rec")) assertTrue(f, spoken(f))
        for (f in listOf("", "Music", "Download", "WhatsApp/Media/WhatsApp Audio", "Music/Live Recordings", "Music/Recordings")) assertFalse(f, spoken(f))
    }
}
