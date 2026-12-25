package com.kairoscape.sloreba.play

import kotlinx.coroutines.flow.MutableStateFlow

/** Stops the music after so many minutes. 0: not. */
object Sleep {
    val minutes = MutableStateFlow(0)
}
