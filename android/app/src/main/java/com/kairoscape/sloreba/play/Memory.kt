package com.kairoscape.sloreba.play

import android.content.ContentUris
import android.content.Context
import android.content.pm.PackageManager
import android.Manifest
import android.net.Uri
import android.os.Build
import android.provider.MediaStore
import androidx.annotation.OptIn
import androidx.core.content.edit
import androidx.media3.common.C
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.MediaSession.MediaItemsWithStartPosition
import com.kairoscape.sloreba.library.findSongs

/** Which songs were on, and where: the next start goes on there. */
@OptIn(UnstableApi::class)
class Memory(private val context: Context) {
    private val store = context.getSharedPreferences("queue", Context.MODE_PRIVATE)

    fun saveSongs(player: Player) {
        val ids = (0 until player.mediaItemCount).mapNotNull { player.getMediaItemAt(it).mediaId.toLongOrNull() }.joinToString(",")
        if (ids.isEmpty()) return                            // a file from another app: that is not kept
        store.edit { putString("ids", ids) }
        savePlace(player)
    }

    fun savePlace(player: Player) = if (player.currentMediaItem?.mediaId?.toLongOrNull() == null) Unit else store.edit {
        putInt("index", player.currentMediaItemIndex).putLong("position", player.currentPosition)
        putBoolean("shuffle", player.shuffleModeEnabled).putInt("repeat", player.repeatMode)
        player.currentMediaItem?.mediaMetadata?.let { putString("title", it.title?.toString()).putString("artist", it.artist?.toString()) }
    }

    /** Whether there is anything to go on with. Quick, so it can be asked anywhere. */
    fun something(): Boolean {
        val permission = if (Build.VERSION.SDK_INT >= 33) Manifest.permission.READ_MEDIA_AUDIO else Manifest.permission.READ_EXTERNAL_STORAGE
        return !store.getString("ids", null).isNullOrEmpty() && context.checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED
    }

    /** What played last, for the widget. */
    val title get() = store.getString("title", null).orEmpty()
    val artist get() = store.getString("artist", null).orEmpty()
    val song: Uri? get() = store.getString("ids", null)?.split(',')?.getOrNull(store.getInt("index", 0))?.toLongOrNull()
        ?.let { ContentUris.withAppendedId(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, it) }

    val shuffle get() = store.getBoolean("shuffle", false)
    val repeat get() = store.getInt("repeat", Player.REPEAT_MODE_ALL)

    /** Reads Android's list of songs, so not for the main thread. Null if there is nothing to go on with. */
    fun load(): MediaItemsWithStartPosition? {
        val ids = store.getString("ids", null)?.split(',')?.mapNotNull(String::toLongOrNull).orEmpty()
        if (ids.isEmpty()) return null
        val songs = try {
            findSongs(context).associateBy { it.id }
        } catch (_: RuntimeException) {                      // not allowed to see the songs any more, or Android's list is broken
            return null
        }
        val index = store.getInt("index", 0)
        val there = ids.withIndex().filter { it.value in songs }
        if (there.isEmpty()) {
            store.edit { remove("ids") }                     // all of them are gone: headphones need not ask again
            return null
        }
        val same = there.indexOfFirst { it.index == index }  // the song may be gone, or others before it
        return MediaItemsWithStartPosition(
            there.map { songs.getValue(it.value).item() }, maxOf(same, 0),
            if (same >= 0) store.getLong("position", 0) else C.TIME_UNSET,
        )
    }
}
