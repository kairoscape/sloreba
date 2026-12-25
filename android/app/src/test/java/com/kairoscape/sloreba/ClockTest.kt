package com.kairoscape.sloreba

import com.kairoscape.sloreba.sound.Clock
import org.junit.Assert.assertEquals
import org.junit.Test

class ClockTest {
    @Test fun followsTheSpeed() {
        val c = Clock()
        c.clear()
        c.note(1000, 0.0)                        // still the end of the song before
        c.note(2000, 800.0)                      // 0.8x
        c.note(3000, 2100.0)                     // 1.3x
        assertEquals(0.0, c.songAt(500.0), 1e-9)
        assertEquals(400.0, c.songAt(1500.0), 1e-9)
        assertEquals(1450.0, c.songAt(2500.0), 1e-9)
        assertEquals(2100.0, c.songAt(9000.0), 1e-9)
    }

    @Test fun forgetsWhatIsLongPast() {
        val c = Clock()
        c.clear()
        for (i in 1..5000) c.note(i * 100L, i * 50.0)
        assertEquals(249_975.0, c.songAt(499_950.0), 1e-6)
    }
}
