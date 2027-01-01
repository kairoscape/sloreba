package com.kairoscape.sloreba.play

import androidx.annotation.OptIn
import androidx.media3.common.ForwardingSimpleBasePlayer
import androidx.media3.common.PlaybackParameters
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import com.kairoscape.sloreba.sound.Sound

/**
 * The player as everyone outside the app sees it. With the real speed, so that the bar on the lock screen moves as fast
 * as the song does. And without the queue, only the song that plays: else Android works through all of it with every
 * change, and a tap in a list of thousands of songs holds up the screen. The app asks the player itself.
 */
@OptIn(UnstableApi::class)
class SpeedPlayer(player: Player) : ForwardingSimpleBasePlayer(player) {
    fun speedChanged() = invalidateState()

    override fun getState(): State =
        super.getState().let {
            it.buildUpon().setPlaybackParameters(PlaybackParameters(Sound.params.value.speed))
                .setAvailableCommands(it.availableCommands.buildUpon().remove(Player.COMMAND_GET_TIMELINE).build()).build()
        }

    override fun handleSetPlaybackParameters(playbackParameters: PlaybackParameters): ListenableFuture<*> {
        Sound.set(Sound.params.value.copy(speed = playbackParameters.speed.coerceIn(.5f, 2f)))
        return Futures.immediateVoidFuture()
    }
}
