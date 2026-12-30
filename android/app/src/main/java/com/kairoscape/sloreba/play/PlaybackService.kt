package com.kairoscape.sloreba.play

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import androidx.annotation.OptIn
import androidx.core.net.toUri
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.session.CacheBitmapLoader
import androidx.media3.session.DefaultMediaNotificationProvider
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSession.MediaItemsWithStartPosition
import androidx.media3.session.MediaSessionService
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import com.google.common.util.concurrent.SettableFuture
import com.kairoscape.sloreba.MainActivity
import com.kairoscape.sloreba.R
import com.kairoscape.sloreba.sound.Sound
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** Plays in the background: with the screen off, from the lock screen, from headphones. */
@kotlin.OptIn(FlowPreview::class)
@OptIn(UnstableApi::class)
class PlaybackService : MediaSessionService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var player: Player
    private lateinit var memory: Memory
    private lateinit var covers: Covers
    private lateinit var before: Deferred<MediaItemsWithStartPosition?>        // read once at the start, for whoever asks first
    private var session: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        Sound.load(this)
        memory = Memory(this)
        covers = Covers(this)
        before = scope.async(Dispatchers.IO) { memory.load() }
        val reserve = Reserve(this)
        player = songPlayer(this, reserve)
        player.shuffleModeEnabled = memory.shuffle
        player.repeatMode = memory.repeat
        player.addListener(listener)
        val outside = SpeedPlayer(player)
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        session = MediaSession.Builder(this, outside).setSessionActivity(open).setCallback(callback)
            .setBitmapLoader(CacheBitmapLoader(covers)).build()
        // Android files the player's own channel under the quiet ones, which some phones hide. This one makes no sound either.
        getSystemService(NotificationManager::class.java).run {
            createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.playing), NotificationManager.IMPORTANCE_DEFAULT).apply {
                    setSound(null, null)
                    enableVibration(false)
                    setShowBadge(false)
                    lockscreenVisibility = Notification.VISIBILITY_PUBLIC
                },
            )
            deleteNotificationChannel(DefaultMediaNotificationProvider.DEFAULT_CHANNEL_ID)
        }
        setMediaNotificationProvider(
            DefaultMediaNotificationProvider.Builder(this).setChannelId(CHANNEL).setChannelName(R.string.playing).build()
                .apply { setSmallIcon(R.drawable.ic_playing) },
        )
        scope.launch { Sound.params.map { it.speed }.distinctUntilChanged().drop(1).collect { outside.speedChanged() } }
        scope.launch { Sound.params.drop(1).debounce(600).collect { Sound.save(this@PlaybackService) } }
        scope.launch { Watching.now.collect { reserve.watched(it) } }
        scope.launch {
            Sleep.minutes.collectLatest { minutes ->
                if (minutes == 0) return@collectLatest
                delay(minutes * 60_000L)
                try {
                    for (step in 40 downTo 1) {              // softly
                        player.volume = step / 40f
                        delay(150)
                    }
                    player.pause()
                } finally {                                  // also when it was put off meanwhile
                    player.volume = 1f
                }
                Sleep.minutes.value = 0
            }
        }
        scope.launch {                                       // go on where it stopped, once the songs are read
            val before = before.await() ?: return@launch
            if (player.mediaItemCount == 0) player.setMediaItems(before.mediaItems, before.startIndex, before.startPositionMs)
        }
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo) = session

    private val callback = object : MediaSession.Callback {
        // On the way here from a screen, an item loses its address.
        override fun onAddMediaItems(
            mediaSession: MediaSession, controller: MediaSession.ControllerInfo, mediaItems: List<MediaItem>,
        ): ListenableFuture<List<MediaItem>> = Futures.immediateFuture(
            mediaItems.mapNotNull { item -> item.mediaId.toLongOrNull()?.let { item.buildUpon().setUri(address(it)).build() } },
        )

        override fun onPlaybackResumption(
            mediaSession: MediaSession, controller: MediaSession.ControllerInfo, isForPlayback: Boolean,
        ): ListenableFuture<MediaItemsWithStartPosition> {
            val answer = SettableFuture.create<MediaItemsWithStartPosition>()
            scope.launch {
                val before = if (player.mediaItemCount == 0 && !before.isCompleted) before.await() else withContext(Dispatchers.IO) { memory.load() }
                if (before != null) answer.set(before) else answer.setException(UnsupportedOperationException())
            }
            return answer
        }
    }

    private fun address(id: Long): Uri = "content://media/external/audio/media/$id".toUri()

    private val listener = object : Player.Listener {
        private var failures = 0

        override fun onTimelineChanged(timeline: androidx.media3.common.Timeline, reason: Int) {
            if (reason == Player.TIMELINE_CHANGE_REASON_PLAYLIST_CHANGED && !timeline.isEmpty) memory.saveSongs(player)
        }

        override fun onIsPlayingChanged(isPlaying: Boolean) {
            if (isPlaying) failures = 0 else if (player.mediaItemCount > 0) memory.savePlace(player)
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            if (mediaItem != null) memory.savePlace(player)
        }

        override fun onShuffleModeEnabledChanged(shuffleModeEnabled: Boolean) = memory.savePlace(player)
        override fun onRepeatModeChanged(repeatMode: Int) = memory.savePlace(player)

        /** A song that is gone or broken: go on with the next one, but not for ever. */
        override fun onPlayerError(error: PlaybackException) {
            val name = player.currentMediaItem?.mediaMetadata?.title
            Trouble.now.value = if (name.isNullOrEmpty()) "That song can't be played" else "“$name” can't be played"
            if (++failures > minOf(player.mediaItemCount, 5) || !player.hasNextMediaItem()) return
            player.seekToNextMediaItem()
            player.prepare()
        }
    }

    /** The app was swiped away: that closes it, music and all. Going to another app does not. */
    override fun onTaskRemoved(rootIntent: Intent?) {
        pauseAllPlayersAndStopSelf()
    }

    override fun onDestroy() {
        if (player.mediaItemCount > 0) memory.savePlace(player)
        Sound.save(this)
        scope.cancel()
        session?.release()
        player.release()
        covers.release()
        session = null
        super.onDestroy()
    }

    private companion object {
        const val CHANNEL = "playing"
    }
}
