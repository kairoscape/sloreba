package com.kairoscape.sloreba.play

import android.content.Context
import android.content.Intent
import androidx.annotation.OptIn
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.MediaButtonReceiver

/**
 * "Play" on headphones while the app is closed. Android closes an app by force that is woken up like this and then
 * plays nothing, so it only wakes up if there is something to go on with.
 */
@OptIn(UnstableApi::class)
class HeadphoneButton : MediaButtonReceiver() {
    override fun shouldStartForegroundService(context: Context, intent: Intent): Boolean = Memory(context).something()
}
