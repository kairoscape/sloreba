package com.kairoscape.sloreba

import android.app.Application
import android.content.ComponentName
import android.content.Context
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.core.content.edit
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import androidx.core.content.ContextCompat
import com.google.common.util.concurrent.ListenableFuture
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.library.Pictures
import com.kairoscape.sloreba.library.Song
import com.kairoscape.sloreba.library.entry
import com.kairoscape.sloreba.library.Waves
import com.kairoscape.sloreba.library.plain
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
import kotlinx.coroutines.flow.flowOn
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.concurrent.CancellationException
import java.util.concurrent.ExecutionException

/** What the player is doing. The place in the song is asked for when it is drawn. */
data class Now(
    val id: Long = 0, val title: String = "", val artist: String = "", val seconds: Float = 0f,
    val playing: Boolean = false, val shuffle: Boolean = false, val repeat: Int = Player.REPEAT_MODE_ALL,
)

/** what: the place, the order and the words searched for; with another one the list starts at its top again. found: by searching. */
data class Shown(val songs: List<Song> = emptyList(), val what: Any? = null, val found: Boolean = false)

class AppModel(app: Application) : AndroidViewModel(app) {
    val taste = Taste(app)
    val waves = Waves(app)
    val songs = MutableStateFlow<List<Song>?>(null)          // null: not read yet
    val place = MutableStateFlow<Place>(Place.All)
    val search = MutableStateFlow<String?>(null)             // null: not searching
    val now = MutableStateFlow<Now?>(null)                   // null: nothing chosen yet
    val open = MutableStateFlow(false)                       // the player, over the list

    private val order = app.getSharedPreferences("list", Context.MODE_PRIVATE)
    val sort = MutableStateFlow(Sort.entries.firstOrNull { it.name == order.getString("sort", null) } ?: Sort.Name)

    /** The songs on the screen, in order. */
    val shown: StateFlow<Shown> = combine(songs, place, search, Lists.kept, sort) { all, place, search, kept, sort ->
        val here = place.songs(all.orEmpty(), kept, sort)
        val asked = plain(search.orEmpty())
        val words = asked.split(' ').filter { it.isNotEmpty() }
        Shown(if (words.isEmpty()) here else here.filter { s -> words.all { it in s.words } }, Triple(place, sort, asked), words.isNotEmpty())
    }.flowOn(Dispatchers.Default).stateIn(viewModelScope, SharingStarted.WhileSubscribed(5000), Shown())

    fun sort(by: Sort) {
        sort.value = by
        order.edit { putString("sort", by.name) }
    }

    /**
     * The player itself: its service runs in this app. Through the controller every command would take the whole queue
     * there and back, packed and unpacked, and a tap in a list of thousands of songs would hold up the screen. The
     * controller only keeps the service here, and says when it is gone.
     */
    private var player: Player? = null
    private var controller: MediaController? = null
    private var queue: List<Long> = emptyList()              // what was given to the player last
    private var reading: Job? = null

    init {
        Sound.load(app)
        Lists.load(app)
        Pictures.load(app)
        connect()
        viewModelScope.launch(Dispatchers.IO) { taste.themes }                // the others, for the settings
    }

    private var coming: ListenableFuture<MediaController>? = null
    private var wanted: ((Player) -> Unit)? = null  // asked for before the player was there
    private var closed = false

    /** To the player, which lives in its own service. Android may close that: then again, when it is needed. */
    fun connect() {
        if (closed || player != null || coming != null) return
        val app = getApplication<Application>()
        val lost = object : MediaController.Listener {
            override fun onDisconnected(controller: MediaController) {
                if (closed || this@AppModel.controller !== controller) return
                this@AppModel.controller = null
                player = null
                now.value = null
                controller.release()
            }
        }
        val next = MediaController.Builder(app, SessionToken(app, ComponentName(app, PlaybackService::class.java))).setListener(lost).buildAsync()
        coming = next
        next.addListener({
            coming = null
            val c = try {
                next.get()
            } catch (_: ExecutionException) {                // the service didn't answer
                null
            } catch (_: CancellationException) {
                null
            }
            val p = PlaybackService.player
            if (c == null || p == null || closed) {
                c?.release()
                if (!closed && wanted != null) Trouble.now.value = "The player didn't start. Please try again."
                wanted = null
                return@addListener
            }
            controller = c
            player = p
            queue = emptyList()
            p.addListener(listener)
            look(p)
            wanted?.invoke(p)
            wanted = null
        }, ContextCompat.getMainExecutor(app))
    }

    private val listener = object : Player.Listener {
        override fun onEvents(player: Player, events: Player.Events) {
            look(player)
            if (lookingAtQueue && events.containsAny(Player.EVENT_TIMELINE_CHANGED, Player.EVENT_SHUFFLE_MODE_ENABLED_CHANGED)) queued.value = queueOf(player)
        }
    }

    /** The app is left: what still waits must not start behind the owner's back, and Android wouldn't let it. */
    fun leave() {
        wanted = null
    }

    /** Now, or as soon as the player is there. */
    private fun ask(work: (Player) -> Unit) {
        val p = player
        if (p != null) return work(p)
        wanted = work
        connect()
    }

    private fun look(p: Player) {
        val item = p.currentMediaItem
        index.value = p.currentMediaItemIndex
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
                    readSongs(getApplication()).also { Lists.heal(getApplication(), it) }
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

    /** All of these, by chance. */
    fun shuffled(list: List<Song>) = ask { p ->
        if (list.isEmpty()) return@ask
        queue = list.map { it.id }
        p.shuffleModeEnabled = true
        p.setMediaItems(list.map(Song::item), list.indices.random(), 0)
        p.prepare()
        p.play()
    }

    /** A file from another app. It is played, and not kept. */
    fun open(file: Uri, name: String) = ask { p ->
        queue = emptyList()
        p.setMediaItem(
            MediaItem.Builder().setMediaId("file").setUri(file)
                .setMediaMetadata(MediaMetadata.Builder().setTitle(name).setIsPlayable(true).setIsBrowsable(false).build()).build(),
        )
        p.prepare()
        p.play()
        open.value = true
    }

    /** A song of this phone that another app asked for: with its cover, its words and its shape. */
    fun open(song: Song) {
        play(listOf(song), song)
        open.value = true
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

    /** The song that gets the words from the file being chosen. */
    var lyricsFor: Song? = null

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

    // --- what comes next --------------------------------------------------------------------
    /** at: where the player has it. */
    data class Queued(val at: Int, val id: Long, val title: String, val artist: String)

    /** In the order they are played in; null while nobody looks. */
    val queued = MutableStateFlow<List<Queued>?>(null)
    private var lookingAtQueue = false

    fun lookAtQueue(yes: Boolean) {
        lookingAtQueue = yes
        queued.value = if (yes) player?.let(::queueOf) else null
    }

    private fun queueOf(p: Player): List<Queued> {
        val all = p.currentTimeline
        val list = ArrayList<Queued>(all.windowCount)
        var at = all.getFirstWindowIndex(p.shuffleModeEnabled)
        while (at != C.INDEX_UNSET && list.size < all.windowCount) {
            val item = p.getMediaItemAt(at)
            list += Queued(at, item.mediaId.toLongOrNull() ?: 0, item.mediaMetadata.title?.toString().orEmpty(), item.mediaMetadata.artist?.toString().orEmpty())
            at = all.getNextWindowIndex(at, Player.REPEAT_MODE_OFF, p.shuffleModeEnabled)
        }
        return list
    }

    /** Where in the queue the player is. */
    val index = MutableStateFlow(0)

    fun jump(at: Int) = ask { p ->
        p.seekTo(at, 0)
        p.prepare()
        p.play()
    }

    fun moveQueued(from: Int, to: Int) = ask { p ->
        queue = emptyList()
        p.moveMediaItem(from, to)
    }

    fun removeQueued(at: Int) = ask { p ->
        queue = emptyList()
        p.removeMediaItem(at)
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

    // --- the owner's lists --------------------------------------------------------------------
    fun heart(song: Song) = Lists.heart(getApplication(), song.entry)
    fun heart(id: Long) = songs.value?.firstOrNull { it.id == id }?.let(::heart)
    fun create(name: String, songs: List<Song>): Long = Lists.create(getApplication(), name, songs)
    fun rename(key: Long, name: String) = Lists.rename(getApplication(), key, name)
    fun addTo(key: Long, songs: List<Song>) = Lists.add(getApplication(), key, songs)
    fun removeFrom(key: Long, song: Song) = Lists.remove(getApplication(), key, song.id)
    fun moveIn(key: Long, song: Song, to: Song) = Lists.move(getApplication(), key, song.id, to.id)

    fun delete(key: Long) {
        if (place.value == Place.List(key)) place.value = Place.All
        Lists.delete(getApplication(), key)
    }

    override fun onCleared() {
        closed = true
        getApplication<Application>().contentResolver.unregisterContentObserver(changes)
        coming?.let(MediaController::releaseFuture)
        player?.removeListener(listener)
        controller?.release()
    }
}
