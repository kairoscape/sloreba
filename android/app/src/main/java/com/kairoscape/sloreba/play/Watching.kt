package com.kairoscape.sloreba.play

import kotlinx.coroutines.flow.MutableStateFlow

/** What the service has to know about the screens. */
object Watching {
    /** Whether someone is looking at the app: then sliders should be heard at once. */
    val now = MutableStateFlow(false)

    /** Counts up when notifications were allowed while music plays: the player is shown there from then on. */
    val allowed = MutableStateFlow(0)
}
