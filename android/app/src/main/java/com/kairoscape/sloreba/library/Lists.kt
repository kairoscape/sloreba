package com.kairoscape.sloreba.library

import android.content.Context
import android.provider.MediaStore
import android.util.AtomicFile
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException

/**
 * A song as the owner's lists know it: Android's number for it, and its name. The number changes when a file is
 * moved or the phone is a new one; by its name it is found again.
 */
data class Entry(val id: Long, val mark: String)
data class Playlist(val key: Long, val name: String, val songs: List<Entry>)

/** Everything the owner put together: songs with a heart, and playlists. index: which list of Android's the numbers are from. */
data class Kept(val hearts: List<Entry> = emptyList(), val lists: List<Playlist> = emptyList(), val index: String = "") {
    fun toJson(): String {
        fun songs(all: List<Entry>) = JSONArray().apply { for (e in all) put(JSONObject().put("id", e.id).put("song", e.mark)) }
        return JSONObject().put("index", index).put("hearts", songs(hearts)).put(
            "lists", JSONArray().apply { for (l in lists) put(JSONObject().put("key", l.key).put("name", l.name).put("songs", songs(l.songs))) },
        ).toString()
    }

    /** With the numbers the songs have now. Songs that aren't there stay in the lists: a card may only be out. */
    fun healed(songs: List<Song>, index: String): Kept {
        val marks = songs.associate { it.id to it.mark }
        val ids = HashMap<String, Long>(songs.size * 2).apply { for (s in songs) putIfAbsent(s.mark, s.id) }
        val same = this.index.isEmpty() || this.index == index
        fun heal(e: Entry): Entry {
            val here = if (same) marks[e.id] else null
            return when {
                here != null -> if (here == e.mark) e else e.copy(mark = here)            // it got another title
                e.mark.isEmpty() -> e
                else -> ids[e.mark]?.let { e.copy(id = it) } ?: if (same) e else e.copy(id = -1)
            }
        }
        return Kept(hearts.map(::heal), lists.map { it.copy(songs = it.songs.map(::heal)) }, index)
    }

    companion object {
        fun parse(text: String): Kept {
            val o = JSONObject(text)
            fun songs(a: JSONArray?) = (0 until (a?.length() ?: 0)).map { a!!.getJSONObject(it).run { Entry(optLong("id", -1), optString("song")) } }
            val lists = o.optJSONArray("lists") ?: JSONArray()
            return Kept(
                songs(o.optJSONArray("hearts")),
                (0 until lists.length()).map { lists.getJSONObject(it).run { Playlist(getLong("key"), optString("name"), songs(optJSONArray("songs"))) } },
                o.optString("index"),
            )
        }
    }
}

val Song.mark: String get() = "$title\u001f$artist\u001f${seconds.toInt()}"
val Song.entry: Entry get() = Entry(id, mark)

/** The owner's lists, for the whole app. Written down after every change. */
object Lists {
    private val state = MutableStateFlow(Kept())
    val kept: StateFlow<Kept> = state.asStateFlow()
    private val loved = MutableStateFlow<Set<Long>>(emptySet())
    val hearts: StateFlow<Set<Long>> = loved.asStateFlow()
    private val writing = CoroutineScope(SupervisorJob() + Dispatchers.IO.limitedParallelism(1))
    private var loaded = false

    fun load(context: Context) {
        if (loaded) return
        loaded = true
        val file = file(context)
        show(
            try {
                Kept.parse(String(file.readFully()))
            } catch (_: IOException) {                       // none yet; before 1.0.0 there were only hearts, kept elsewhere
                Kept(before(context))
            } catch (_: JSONException) {
                Kept(before(context))
            },
        )
    }

    private fun before(context: Context) = context.getSharedPreferences("favourites", Context.MODE_PRIVATE)
        .getStringSet("ids", null).orEmpty().mapNotNull(String::toLongOrNull).map { Entry(it, "") }

    private fun show(k: Kept) {
        state.value = k
        loved.value = k.hearts.mapTo(HashSet()) { it.id }
    }

    private fun set(context: Context, k: Kept) {
        if (k == state.value) return
        show(k)
        val app = context.applicationContext
        writing.launch {
            val file = file(app)
            val out = try {
                file.startWrite()
            } catch (_: IOException) {                       // no room left on the phone
                return@launch
            }
            try {
                out.write(state.value.toJson().toByteArray())
                file.finishWrite(out)
            } catch (_: IOException) {
                file.failWrite(out)                          // the last good one stays
            }
        }
    }

    /** Android's list was read: put right what has other numbers now. */
    fun heal(context: Context, songs: List<Song>) {
        if (songs.isEmpty()) return
        val index = try {
            MediaStore.getVersion(context)
        } catch (_: RuntimeException) {
            ""
        }
        set(context, state.value.healed(songs, index))
    }

    fun heart(context: Context, song: Entry) = state.value.let { k ->
        set(context, k.copy(hearts = if (k.hearts.any { it.id == song.id }) k.hearts.filter { it.id != song.id } else k.hearts + song))
    }

    /** A new playlist; its key. */
    fun create(context: Context, name: String, songs: List<Song>): Long = state.value.let { k ->
        val key = (k.lists.maxOfOrNull { it.key } ?: 0) + 1
        set(context, k.copy(lists = k.lists + Playlist(key, name, songs.distinctBy { it.id }.map(Song::entry))))
        key
    }

    fun delete(context: Context, key: Long) = set(context, state.value.let { k -> k.copy(lists = k.lists.filter { it.key != key }) })
    fun rename(context: Context, key: Long, name: String) = change(context, key) { it.copy(name = name) }

    /** Songs that are in it already stay where they are. */
    fun add(context: Context, key: Long, songs: List<Song>) = change(context, key) { l ->
        val there = l.songs.mapTo(HashSet()) { it.id }
        l.copy(songs = l.songs + songs.filter { it.id !in there }.map(Song::entry))
    }

    fun remove(context: Context, key: Long, id: Long) = change(context, key) { l -> l.copy(songs = l.songs.filter { it.id != id }) }

    /** Puts one song where another is. By their numbers, because some songs of the list may not be here now. */
    fun move(context: Context, key: Long, id: Long, to: Long) = change(context, key) { l -> l.copy(songs = l.songs.moved(id, to)) }

    private fun change(context: Context, key: Long, how: (Playlist) -> Playlist) =
        set(context, state.value.let { k -> k.copy(lists = k.lists.map { if (it.key == key) how(it) else it }) })

    private fun file(context: Context) = AtomicFile(File(context.filesDir, "lists.json"))
}

fun List<Entry>.moved(id: Long, to: Long): List<Entry> {
    val from = indexOfFirst { it.id == id }
    val at = indexOfFirst { it.id == to }
    if (from < 0 || at < 0) return this
    return toMutableList().apply { add(at, removeAt(from)) }
}
