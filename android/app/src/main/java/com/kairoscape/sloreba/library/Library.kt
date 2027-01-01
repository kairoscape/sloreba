package com.kairoscape.sloreba.library

import android.content.ContentUris
import android.content.Context
import android.icu.text.Collator
import android.icu.text.RuleBasedCollator
import android.net.Uri
import android.os.Build
import android.provider.MediaStore.Audio.Media
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import java.text.Normalizer

data class Song(
    val id: Long, val title: String, val artist: String, val album: String,
    val folder: String, val folderName: String, val seconds: Float, val added: Long, val track: Int = 0,
) {
    val uri: Uri get() = ContentUris.withAppendedId(Media.EXTERNAL_CONTENT_URI, id)
    /** What a search looks in. */
    val words: String by lazy(LazyThreadSafetyMode.PUBLICATION) { plain("$title $artist") }
    /** What stands under the title. */
    val under: String get() = artist.ifEmpty { folderName }

    fun item(): MediaItem = MediaItem.Builder().setMediaId(id.toString()).setUri(uri).setMediaMetadata(
        MediaMetadata.Builder().setTitle(title).setArtist(under).setAlbumTitle(album)
            .setArtworkUri(uri)                              // the cover is in the song itself: see play/Covers.kt
            .setDurationMs((seconds * 1000).toLong()).setIsPlayable(true).setIsBrowsable(false).build(),
    ).build()
}

/** The songs on this phone, by name. Android keeps the list; this only asks for it. */
fun readSongs(context: Context): List<Song> {
    val songs = findSongs(context)
    val names = Collator.getInstance()
    (names as? RuleBasedCollator)?.numericCollation = true          // "Track 2" before "Track 10"
    val keys = songs.associateWith { names.getCollationKey(it.title) }
    return songs.sortedBy { keys.getValue(it) }
}

/** The same, in no order: much quicker when there are thousands. */
fun findSongs(context: Context): List<Song> {
    val paths = Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q
    @Suppress("DEPRECATION") val place = if (paths) Media.RELATIVE_PATH else Media.DATA
    val columns = arrayOf(Media._ID, Media.TITLE, Media.ARTIST, Media.ALBUM, Media.DURATION, Media.DATE_ADDED, place, Media.TRACK)
    val songs = ArrayList<Song>()
    context.contentResolver.query(Media.EXTERNAL_CONTENT_URI, columns, "${Media.IS_MUSIC} != 0", null, null)?.use { c ->
        while (c.moveToNext()) {
            val path = c.getString(6).orEmpty()
            val folder = (if (paths) path else path.substringBeforeLast('/', "")).trimEnd('/')
            if (spoken(folder)) continue
            songs += Song(
                c.getLong(0), c.getString(1).orEmpty().trim().ifEmpty { "Untitled" }, known(c.getString(2)), known(c.getString(3)),
                folder, folder.substringAfterLast('/').ifEmpty { "Phone" }, c.getLong(4).coerceAtLeast(0) / 1000f, c.getLong(5), c.getInt(7),   // a broken file can be less than nothing long
            )
        }
    }
    return songs
}

private val SPOKEN = setOf("voice recorder", "sound_recorder", "sound recorder", "soundrecorder", "callrecordings", "call recordings", "call_rec")

/** Folders of what people said, not of music: Android calls voice messages and recorded calls music too. */
fun spoken(folder: String): Boolean = folder.lowercase().split('/').let { path ->
    path.first() == "recordings" || path.any { it in SPOKEN || "voice note" in it || "voice message" in it }
}

/** For searching: "Beyonce" finds "Beyoncé". */
fun plain(name: String): String = Normalizer.normalize(name, Normalizer.Form.NFD).replace(MARKS, "").lowercase()

private val MARKS = Regex("\\p{Mn}+")

private fun known(name: String?): String = name?.trim()?.takeIf { it != "<unknown>" }.orEmpty()
