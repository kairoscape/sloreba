package com.kairoscape.sloreba.library

import android.content.Context
import android.net.Uri
import android.util.AtomicFile
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.Charset
import java.security.MessageDigest

private const val LARGEST = 512 * 1024           // bytes; the words of a song are a few thousand

/** A line, and when it is sung in the song as it is in the file, in seconds. */
data class Verse(val at: Float?, val text: String)

/** The words of a song. timed: they say when each line is sung. */
data class Lyrics(val lines: List<Verse>, val timed: Boolean) {
    /** The line that is sung now; -1 before the first. */
    fun at(seconds: Float): Int = if (timed) lines.indexOfLast { it.at!! <= seconds } else -1

    companion object {
        private val TIME = Regex("""\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?]""")
        private val WORD = Regex("""<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>""")                  // some files time every word
        private val ABOUT = Regex("""^\[([A-Za-z#]+):(.*)]$""")                            // [ar:Artist], [offset:200]

        /** From an .lrc file or plain text. null: there are no words in it. */
        fun parse(text: String): Lyrics? {
            if ('\u0000' in text) return null                                             // some other kind of file
            var early = 0f
            val timed = mutableListOf<Verse>()
            val plain = mutableListOf<String>()
            for (raw in text.removePrefix("\uFEFF").lineSequence()) {
                val line = raw.trim()
                val about = ABOUT.find(line)
                if (about != null && !TIME.matches(line)) {
                    if (about.groupValues[1].equals("offset", true)) early = (about.groupValues[2].trim().toFloatOrNull() ?: 0f) / 1000
                    continue
                }
                var rest = line
                val times = mutableListOf<Float>()                                         // a chorus may have several
                while (true) {
                    val t = TIME.matchAt(rest, 0) ?: break
                    val (minutes, seconds, part) = t.destructured
                    times += minutes.toInt() * 60 + seconds.toInt() + (if (part.isEmpty()) 0f else "0.$part".toFloat())
                    rest = rest.substring(t.range.last + 1).trimStart()
                }
                rest = rest.replace(WORD, "").trim()
                for (t in times) timed += Verse(t, rest)
                if (rest.isNotEmpty() || plain.lastOrNull()?.isNotEmpty() == true) plain += rest
            }
            if (timed.count { it.text.isNotEmpty() } > 1) return Lyrics(timed.map { it.copy(at = maxOf(0f, it.at!! - early)) }.sortedBy { it.at }, true)
            return plain.dropLastWhile { it.isEmpty() }.ifEmpty { return null }.let { all -> Lyrics(all.map { Verse(null, it) }, false) }
        }

        /** As text, however it was written down. */
        fun decode(bytes: ByteArray): String {
            fun starts(vararg b: Int) = bytes.size >= b.size && b.indices.all { bytes[it] == b[it].toByte() }
            if (starts(0xFF, 0xFE) || starts(0xFE, 0xFF)) return String(bytes, Charsets.UTF_16)
            return try {
                Charsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString()
            } catch (_: CharacterCodingException) {
                String(bytes, Charset.forName("windows-1252"))
            }
        }
    }
}

/** The words the owner gave to songs, each in a file of its own, found by the song's name (see Song.mark). */
object Texts {
    private val changes = MutableStateFlow(0)
    /** Goes up whenever words came or went. */
    val changed: StateFlow<Int> = changes.asStateFlow()

    suspend fun of(context: Context, song: Song): Lyrics? = withContext(Dispatchers.IO) {
        try {
            Lyrics.parse(String(file(context, song).readFully()))
        } catch (_: IOException) {                           // it has none
            null
        }
    }

    /** What is in this file. null: it can't be read, or there are no words in it. */
    suspend fun read(context: Context, uri: Uri): String? = withContext(Dispatchers.IO) {
        try {
            context.contentResolver.openInputStream(uri)?.use { from ->
                val bytes = ByteArray(LARGEST + 1)
                var n = 0
                while (n < bytes.size) {
                    val k = from.read(bytes, n, bytes.size - n)
                    if (k < 0) break
                    n += k
                }
                if (n > LARGEST) null else Lyrics.decode(bytes.copyOf(n))
            }
        } catch (_: IOException) {
            null
        } catch (_: RuntimeException) {                      // whatever the other app does wrong
            null
        }
    }

    /** Whether they are kept. */
    suspend fun keep(context: Context, song: Song, text: String): Boolean = withContext(Dispatchers.IO) {
        if (text.length > LARGEST || Lyrics.parse(text) == null) return@withContext false
        val file = file(context, song)
        val out = try {
            file.baseFile.parentFile?.mkdirs()
            file.startWrite()
        } catch (_: IOException) {                           // no room left on the phone
            return@withContext false
        }
        try {
            out.write(text.toByteArray())
            file.finishWrite(out)
        } catch (_: IOException) {
            file.failWrite(out)
            return@withContext false
        }
        changes.value++
        true
    }

    suspend fun remove(context: Context, song: Song) = withContext(Dispatchers.IO) {
        file(context, song).delete()
        changes.value++
    }

    private fun file(context: Context, song: Song): AtomicFile {
        val name = MessageDigest.getInstance("SHA-256").digest(song.mark.toByteArray()).take(16).joinToString("") { "%02x".format(it) }
        return AtomicFile(File(File(context.filesDir, "lyrics"), "$name.txt"))
    }
}
