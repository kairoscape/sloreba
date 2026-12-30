package com.kairoscape.sloreba

import com.kairoscape.sloreba.library.Kept
import com.kairoscape.sloreba.library.Song

/** Where songs are looked at. */
sealed interface Place {
    data object All : Place
    data object Favourite : Place
    data object Newest : Place
    data class List(val key: Long) : Place
    data class Artist(val name: String) : Place
    data class Album(val name: String) : Place
    data class Folder(val path: String, val name: String) : Place

    fun title(kept: Kept): String = when (this) {
        All -> "All songs"
        Favourite -> "Favourites"
        Newest -> "Newest"
        is List -> kept.lists.firstOrNull { it.key == key }?.name.orEmpty()
        is Artist -> name
        is Album -> name
        is Folder -> name
    }

    /** What is there, in order. Playlists and albums have an order of their own. */
    fun songs(all: kotlin.collections.List<Song>, kept: Kept, sort: Sort): kotlin.collections.List<Song> = when (this) {
        All -> sort.of(all)
        Favourite -> kept.hearts.mapTo(HashSet()) { it.id }.let { ids -> sort.of(all.filter { it.id in ids }) }
        Newest -> all.sortedByDescending { it.added }.take(100)
        is List -> all.associateBy { it.id }.let { by -> kept.lists.firstOrNull { it.key == key }?.songs.orEmpty().mapNotNull { by[it.id] } }
        is Artist -> sort.of(all.filter { it.artist == name })
        is Album -> all.filter { it.album == name }.sortedBy { it.track }
        is Folder -> sort.of(all.filter { it.folder == path })
    }
}

/** all: by name already. */
enum class Sort(val title: String) {
    Name("Title"), Artist("Artist"), Newest("Newest"), Length("Length");

    fun of(all: List<Song>): List<Song> = when (this) {
        Name -> all
        Artist -> all.sortedWith(compareBy({ it.artist.isEmpty() }, { it.artist.lowercase() }))
        Newest -> all.sortedByDescending { it.added }
        Length -> all.sortedBy { it.seconds }
    }
}
