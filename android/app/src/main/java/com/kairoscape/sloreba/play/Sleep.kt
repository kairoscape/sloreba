package com.kairoscape.sloreba.play

import android.os.SystemClock
import kotlinx.coroutines.flow.MutableStateFlow

/** When the music stops by itself. null: it doesn't. */
object Sleep {
    sealed interface Timer {
        /** When the song that plays is over. */
        class Song : Timer

        /** After so long. The time only passes while music plays. */
        class Minutes(val minutes: Int, private val clock: () -> Long = SystemClock::elapsedRealtime) : Timer {
            private var rest = minutes * 60_000L
            private var since: Long? = null                  // null: it waits

            val leftMs: Long get() = since?.let { (rest - (clock() - it)).coerceAtLeast(0) } ?: rest

            fun run() {
                if (since == null) since = clock()
            }

            fun rest() {
                rest = leftMs
                since = null
            }
        }
    }

    val timer = MutableStateFlow<Timer?>(null)

    /** In words: "14 min". null: no timer. */
    fun left(timer: Timer?): String? = when (timer) {
        null -> null
        is Timer.Song -> "after this song"
        is Timer.Minutes -> "in ${((timer.leftMs + 59_999) / 60_000).coerceAtLeast(1)} min"
    }
}
