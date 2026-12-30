package com.kairoscape.sloreba

import android.content.Context
import androidx.core.content.edit

/**
 * Something kept from last time (a broken song in the queue, a picture, a theme) could make every start fail, and
 * then only deleting the app would help. So starts are counted until one goes well: after three bad ones in a row
 * those things are forgotten. Hearts and the sound stay.
 */
object Start {
    private const val BAD = 3
    const val WELL_MS = 10_000L                              // so long without falling over is a good start

    /** Before anything else is read. */
    fun begin(context: Context) {
        val store = store(context)
        var bad = store.getInt("bad", 0)
        if (bad >= BAD) {
            for (name in listOf("queue", "pictures", "look")) context.getSharedPreferences(name, Context.MODE_PRIVATE).edit(commit = true) { clear() }
            bad = 0
        }
        store.edit(commit = true) { putInt("bad", bad + 1) }  // at once: there may be no later
    }

    fun well(context: Context) = store(context).edit { putInt("bad", 0) }

    private fun store(context: Context) = context.getSharedPreferences("start", Context.MODE_PRIVATE)
}
