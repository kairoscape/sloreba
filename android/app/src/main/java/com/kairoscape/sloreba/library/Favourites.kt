package com.kairoscape.sloreba.library

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/** The songs with a heart, by their number in Android's list. */
object Favourites {
    private val state = MutableStateFlow<Set<Long>>(emptySet())
    val ids: StateFlow<Set<Long>> = state.asStateFlow()

    fun load(context: Context) {
        state.value = store(context).getStringSet("ids", null).orEmpty().mapNotNull(String::toLongOrNull).toSet()
    }

    fun toggle(context: Context, id: Long) {
        state.value = state.value.let { if (id in it) it - id else it + id }
        store(context).edit { putStringSet("ids", state.value.mapTo(HashSet(), Long::toString)) }
    }

    private fun store(context: Context) = context.getSharedPreferences("favourites", Context.MODE_PRIVATE)
}
