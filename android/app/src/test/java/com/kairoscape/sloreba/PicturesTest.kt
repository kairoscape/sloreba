package com.kairoscape.sloreba

import com.kairoscape.sloreba.library.pictureFor
import com.kairoscape.sloreba.ui.share
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PicturesTest {
    private val pictures = List(40) { "content://pictures/tree/a/document/a%2FIMG_$it.jpg" }

    @Test fun aSongKeepsItsPicture() {
        for (song in 1L..200L) {
            val mine = pictures[pictureFor(song, 0, pictures)]
            assertEquals(mine, pictures.shuffled().let { it[pictureFor(song, 0, it)] })
        }
    }

    @Test fun newPicturesChangeFewSongs() {
        val more = pictures + List(4) { "content://pictures/tree/a/document/a%2FNEW_$it.jpg" }
        val changed = (1L..1000L).count { pictures[pictureFor(it, 0, pictures)] != more[pictureFor(it, 0, more)] }
        assertTrue("$changed of 1000", changed in 40..160)               // about 4 in 44
    }

    @Test fun allPicturesAreUsedAboutAsOften() {
        val often = (1L..4000L).groupingBy { pictureFor(it, 0, pictures) }.eachCount()
        assertEquals(pictures.size, often.size)
        assertTrue("$often", often.values.all { it in 60..145 })
    }

    @Test fun allOthersComeBeforeOneComesAgain() {
        assertEquals(pictures.indices.toSet(), pictures.indices.map { pictureFor(7, it, pictures) }.toSet())
        assertEquals(pictureFor(7, 0, pictures), pictureFor(7, pictures.size, pictures))
        assertEquals(-1, pictureFor(7, 3, emptyList()))
    }

    @Test fun wordsStayReadable() {
        val (words, night) = .45f to .004f
        assertEquals(1f, share(words, night, .03f, 4.5f), 0f)            // a dark picture may be seen in full
        val white = share(words, night, 1f, 4.5f)
        val grey = share(words, night, .3f, 4.5f)
        assertTrue("$white $grey", white in .1f..<grey && grey < 1f)
        assertEquals(1f, share(.1f, .74f, .9f, 4.5f), 0f)                // light mode: a bright one may
        assertTrue(share(.1f, .74f, 0f, 4.5f) < .2f)
        assertEquals(0f, share(.45f, .2f, 1f, 4.5f), 0f)                 // nothing to give away
    }
}
