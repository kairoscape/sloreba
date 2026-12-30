package com.kairoscape.sloreba.play

import kotlinx.coroutines.flow.MutableStateFlow

/** What went wrong with a song, in words for the screen. null: nothing. */
object Trouble {
    val now = MutableStateFlow<String?>(null)
}
