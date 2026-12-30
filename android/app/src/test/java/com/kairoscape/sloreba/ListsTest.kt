package com.kairoscape.sloreba

import com.kairoscape.sloreba.library.Entry
import com.kairoscape.sloreba.library.Kept
import com.kairoscape.sloreba.library.Playlist
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.entry
import com.kairoscape.sloreba.library.moved
import org.junit.Assert.assertEquals
import org.junit.Test

class ListsTest {
    private fun song(id: Long, title: String, album: String = "", track: Int = 0) = Song(id, title, "Ferns", album, "Music", "Music", 200f, id, track)
    private val old = listOf(song(1, "Harbour"), song(2, "Afterglow"), song(3, "Été “live”"))
    private val kept = Kept(listOf(old[0].entry), listOf(Playlist(7, "Night", listOf(old[2].entry, old[1].entry))), "phone one")

    @Test fun writtenAndReadAgain() = assertEquals(kept, Kept.parse(kept.toJson()))

    /** On a new phone every number belongs to another song. */
    @Test fun foundAgainOnANewPhone() {
        val healed = kept.healed(listOf(song(1, "Afterglow"), song(2, "Été “live”"), song(3, "Harbour")), "phone two")
        assertEquals(listOf(3L), healed.hearts.map { it.id })
        assertEquals(listOf(2L, 1L), healed.lists[0].songs.map { it.id })
    }

    @Test fun movedOrRenamedOnTheSamePhone() {
        val healed = kept.healed(listOf(song(9, "Harbour"), song(2, "Afterglow (new title)")), "phone one")
        assertEquals(9L, healed.hearts[0].id)                                                 // moved: a new number
        assertEquals("Afterglow (new title)", healed.lists[0].songs[1].mark.substringBefore('\u001f'))
        assertEquals(old[2].entry, healed.lists[0].songs[0])                                  // not there: it stays in the list
    }

    @Test fun aSongThatIsNotOnTheNewPhoneNeverBecomesAnother() {
        val healed = kept.healed(listOf(song(1, "Something else")), "phone two")
        assertEquals(-1L, healed.hearts[0].id)
        assertEquals(3L, healed.healed(listOf(song(3, "Harbour")), "phone two").hearts[0].id)  // and is found when it comes
    }

    @Test fun heartsFromBeforeGetTheirNames() = assertEquals(old[1].entry, Kept(listOf(Entry(2, ""))).healed(old, "phone one").hearts[0])

    @Test fun orders() {
        val ids = listOf(1L, 2L, 3L, 4L).map { Entry(it, "") }
        assertEquals(listOf(2L, 3L, 1L, 4L), ids.moved(1, 3).map { it.id })
        assertEquals(listOf(4L, 1L, 2L, 3L), ids.moved(4, 1).map { it.id })
        val album = listOf(song(1, "B", "Tide", 2), song(2, "A", "Tide", 1), song(3, "C"))
        assertEquals(listOf(2L, 1L), Place.Album("Tide").songs(album, kept, Sort.Name).map { it.id })
        assertEquals(listOf(3L, 2L), Place.List(7).songs(old, kept, Sort.Newest).map { it.id })
    }
}
