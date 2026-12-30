package com.kairoscape.sloreba

import android.app.Application
import android.content.ComponentName
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import androidx.core.content.ContextCompat
import com.google.common.util.concurrent.ListenableFuture
import com.kairoscape.sloreba.library.Favourites
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.Waves
import com.kairoscape.sloreba.library.readSongs
import com.kairoscape.sloreba.play.PlaybackService
import com.kairoscape.sloreba.play.Trouble
import com.kairoscape.sloreba.sound.Sound
import com.kairoscape.sloreba.ui.Taste
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.text.Normalizer
import java.util.concurrent.CancellationException
import java.util.concurrent.ExecutionException

/** Where songs are looked at: all of them, those with a heart, the newest, or one folder. */
sealed interface Place {
    data object All : Place
    data object Favourite : Place
    data object Newest : Place
    data class Folder(val path: String, val name: String) : Place

    val title: String
        get() = when (this) {
            All -> "All songs"
            Favourite -> "Favourites"
            Newest -> "Newest"
            is Folder -> name
        }
}

/** What the player is doing. The place in the song is asked for when it is drawn. */
data class Now(
    val id: Long = 0, val title: String = "", val artist: String = "", val seconds: Float = 0f,
    val playing: Boolean = false, val shuffle: Boolean = false, val repeat: Int = Player.REPEAT_MODE_ALL,
)

class AppModel(app: Application) : AndroidViewModel(app) {
    val taste = Taste(app)
    val waves = Waves(app)
    val songs = MutableStateFlow<List<Song>?>(null)          // null: not read yet
    val place = MutableStateFlow<Place>(Place.All)
    val search = MutableStateFlow<String?>(null)             // null: not searching
    val now = MutableStateFlow<Now?>(null)                   // null: nothing chosen yet
    val open = MutableStateFlow(false)                       // the player, over the list

    /** The songs on the screen, in order. */
    val shown: StateFlow<List<Song>> = combine(songs, place, search, Favourites.ids) { all, place, search, hearts ->
        val here = when (place) {
            Place.All -> all.orEmpty()
            Place.Favourite -> all.orEmpty().filter { it.id in hearts }
            Place.Newest -> all.orEmpty().sortedByDescending { it.added }.take(100)
            is Place.Folder -> all.orEmpty().filter { it.folder == place.path }
        }
        val words = plain(search.orEmpty()).split(' ').filter { it.isNotEmpty() }
        if (words.isEmpty()) here else here.filter { s -> plain("${s.title} ${s.artist}").let { name -> words.all { it in name } } }
    }.stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), emptyList())

    private var player: MediaController? = null
    private var queue: List<Long> = emptyList()              // what was given to the player last
    private var reading: Job? = null

    init {
        Sound.load(app)
        Favourites.load(app)
        Pictures.load(app)
        connect()
    }

    private var coming: ListenableFuture<MediaController>? = null
    private var wanted: ((MediaController) -> Unit)? = null  // asked for before the player was there
    private var closed = false

    /** To the player, which lives in its own service. Android may close that: then again, when it is needed. */
    fun connect() {
        if (closed || player != null || coming != null) return
        val app = getApplication<Application>()
        val lost = object : MediaController.Listener {
            override fun onDisconnected(controller: MediaController) {
                if (closed || player !== controller) return
                player = null
                now.value = null
                controller.release()
            }
        }
        val next = MediaController.Builder(app, SessionToken(app, ComponentName(app, PlaybackService::class.java))).setListener(lost).buildAsync()
        coming = next
        next.addListener({
            coming = null
            val p = try {
                next.get()
            } catch (_: ExecutionException) {                // the service didn't answer
                null
            } catch (_: CancellationException) {
                null
            }
            if (p == null || closed) {
                p?.release()
                if (!closed && wanted != null) Trouble.now.value = "The player didn't start. Please try again."
                wanted = null
                return@addListener
            }
            player = p
            queue = emptyList()
            p.addListener(object : Player.Listener {
                override fun onEvents(player: Player, events: Player.Events) = look(player)
            })
            look(p)
            wanted?.invoke(p)
            wanted = null
        }, ContextCompat.getMainExecutor(app))
    }

    /** Now, or as soon as the player is there. */
    private fun ask(work: (MediaController) -> Unit) {
        val p = player
        if (p != null) return work(p)
        wanted = work
        connect()
    }

    private fun look(p: Player) {
        val item = p.currentMediaItem
        if (item == null) {
            now.value = null
            return
        }
        val about = item.mediaMetadata
        now.value = Now(
            item.mediaId.toLongOrNull() ?: 0, about.title?.toString().orEmpty(), about.artist?.toString().orEmpty(),
            (if (p.duration > 0) p.duration else about.durationMs ?: 0) / 1000f, p.isPlaying || p.playWhenReady && p.playbackState == Player.STATE_BUFFERING,
            p.shuffleModeEnabled, p.repeatMode,
        )
    }

    // --- songs ------------------------------------------------------------------------------
    private val changes = object : ContentObserver(Handler(Looper.getMainLooper())) {
        override fun onChange(selfChange: Boolean) = read(800)   // many at once while files are copied
    }
    private var following = false

    /** Read the list of songs, and again whenever it changes. */
    fun follow() {
        if (!following) {
            following = true
            getApplication<Application>().contentResolver.registerContentObserver(MediaStore.Audio.Media.EXTERNAL_CONTENT_URI, true, changes)
            read(0)
        }
    }

    private fun read(wait: Long) {
        reading?.cancel()
        reading = viewModelScope.launch {
            delay(wait)
            songs.value = withContext(Dispatchers.IO) {
                try {
                    readSongs(getApplication())
                } catch (_: SecurityException) {
                    null
                } catch (_: RuntimeException) {              // Android's own list is broken or busy: keep what there was
                    songs.value.orEmpty()
                }
            }
        }
    }

    // --- playing ----------------------------------------------------------------------------
    fun play(list: List<Song>, song: Song) = ask { p ->
        val ids = list.map { it.id }
        val at = ids.indexOf(song.id)
        if (ids == queue && p.mediaItemCount == ids.size) {
            p.seekTo(at, 0)
        } else {
            queue = ids
            p.setMediaItems(list.map(Song::item), at, 0)
        }
        p.prepare()
        p.play()
    }

    fun next(song: Song) = add(song, (player?.currentMediaItemIndex ?: -1) + 1)
    fun last(song: Song) = add(song, player?.mediaItemCount ?: 0)

    private fun add(song: Song, at: Int) = ask { p ->
        queue = emptyList()
        val empty = p.mediaItemCount == 0
        p.addMediaItem(if (empty) 0 else at, song.item())
        if (empty) p.prepare()
    }

    fun toggle() {
        val p = player ?: return
        if (p.playWhenReady && p.playbackState != Player.STATE_ENDED && p.playbackState != Player.STATE_IDLE) {
            p.pause()
        } else {
            if (p.playbackState == Player.STATE_IDLE) p.prepare()
            if (p.playbackState == Player.STATE_ENDED) p.seekTo(p.currentMediaItemIndex, 0)
            p.play()
        }
    }

    fun skip(forward: Boolean) {
        player?.let { if (forward) it.seekToNextMediaItem() else it.seekToPrevious() }
    }

    fun seek(seconds: Float) {
        player?.seekTo((seconds * 1000).toLong())
    }

    /** Seconds into the song, as long as it is at its own speed. */
    fun position(): Float = (player?.currentPosition ?: 0L) / 1000f

    fun shuffle() {
        player?.let { it.shuffleModeEnabled = !it.shuffleModeEnabled }
    }

    fun repeat() {
        player?.let {
            it.repeatMode = when (it.repeatMode) {
                Player.REPEAT_MODE_ALL -> Player.REPEAT_MODE_ONE
                Player.REPEAT_MODE_ONE -> Player.REPEAT_MODE_OFF
                else -> Player.REPEAT_MODE_ALL
            }
        }
    }

    // --- pictures ---------------------------------------------------------------------------
    /** Look what is in the folder of pictures. */
    fun look() {
        viewModelScope.launch { Pictures.read(getApplication()) }
    }

    fun pictures(tree: Uri?) {
        Pictures.choose(getApplication(), tree)
        look()
    }

    fun heart(id: Long) = Favourites.toggle(getApplication(), id)

    override fun onCleared() {
        closed = true
        getApplication<Application>().contentResolver.unregisterContentObserver(changes)
        coming?.let(MediaController::releaseFuture)
        player?.release()
    }
}

/** For searching: "Beyonce" finds "Beyoncé". */
private fun plain(name: String): String = Normalizer.normalize(name, Normalizer.Form.NFD).replace(MARKS, "").lowercase()

private val MARKS = Regex("\\p{Mn}+")
