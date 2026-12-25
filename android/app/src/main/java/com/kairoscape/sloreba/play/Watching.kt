package com.kairoscape.sloreba.play

import kotlinx.coroutines.flow.MutableStateFlow

/** Whether someone is looking at the app: then sliders should be heard at once. */
object Watching {
    val now = MutableStateFlow(false)
}
