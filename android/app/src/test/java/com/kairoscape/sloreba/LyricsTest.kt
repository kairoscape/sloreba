package com.kairoscape.sloreba

import com.kairoscape.sloreba.library.Lyrics
import com.kairoscape.sloreba.library.Verse
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LyricsTest {
    private val timed = Lyrics.parse("[ar:Ferns]\r\n[offset:500]\r\n[00:12.50]Slow <00:13.00>down\r\n[01:05.2][00:30:25]Stay\r\n[00:20]\r\n")!!

    @Test fun linesWithTimes() {
        assertTrue(timed.timed)
        assertEquals(listOf(Verse(12f, "Slow down"), Verse(19.5f, ""), Verse(29.75f, "Stay"), Verse(64.7f, "Stay")), timed.lines)
    }

    @Test fun whichLineIsSung() {
        assertEquals(listOf(-1, 0, 1, 3), listOf(0f, 12f, 25f, 500f).map(timed::at))
    }

    @Test fun plainText() {
        val words = Lyrics.parse("\uFEFF\n\nOne [x2]\n\n\n\nTwo: three\n\n")!!
        assertFalse(words.timed)
        assertEquals(listOf("One [x2]", "", "Two: three"), words.lines.map { it.text })
        assertEquals(-1, words.at(10f))
    }

    @Test fun noWords() {
        for (text in listOf("", " \n ", "[ar:Ferns]\n[ti:Harbour]", "ID3\u0000\u0001abc")) assertNull(Lyrics.parse(text))
    }

    @Test fun oldAndNewWaysToWriteLetters() {
        for (set in listOf(Charsets.UTF_8, Charsets.UTF_16, charset("windows-1252"))) assertEquals("Été", Lyrics.decode("Été".toByteArray(set)))
    }
}
