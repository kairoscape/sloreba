package com.kairoscape.sloreba.play

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import androidx.annotation.OptIn
import androidx.core.net.toUri
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.CacheBitmapLoader
import androidx.media3.session.CommandButton
import androidx.media3.session.DefaultMediaNotificationProvider
import androidx.media3.session.MediaLibraryService
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSession.MediaItemsWithStartPosition
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionError
import androidx.media3.session.SessionResult
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import com.google.common.util.concurrent.SettableFuture
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.library.Entry
import com.kairoscape.sloreba.library.Lists
import com.kairoscape.sloreba.MainActivity
import com.kairoscape.sloreba.R
import com.kairoscape.sloreba.sound.Sound
import kotlinx.coroutines.async
import kotlinx.coroutines.cancel
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.debounce
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.drop
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.FlowPreview
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.withContext

/** Plays in the background: with the screen off, from the lock screen, from headphones. */
@kotlin.OptIn(FlowPreview::class)
@OptIn(UnstableApi::class)
class PlaybackService : MediaLibraryService() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var player: ExoPlayer
    private lateinit var memory: Memory
    private lateinit var covers: Covers
    private lateinit var before: Deferred<MediaItemsWithStartPosition?>        // read once at the start, for whoever asks first
    private var session: MediaLibrarySession? = null
    private val playing = MutableStateFlow(false)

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
        PlaybackService.player = player
        draw = ::widget
        val outside = SpeedPlayer(player)
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        session = MediaLibrarySession.Builder(this, outside, callback).setSessionActivity(open)
            .setBitmapLoader(CacheBitmapLoader(covers)).setMediaButtonPreferences(heart()).build()
        Lists.load(this)
        setListener(object : Listener {
            // Android lets nothing start in the background just now. A tap in the app does.
            override fun onForegroundServiceStartNotAllowedException() {
                Trouble.now.value = "Android stopped the music. Tap play to go on."
            }
        })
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
        scope.launch { Watching.allowed.drop(1).collect { triggerNotificationUpdate() } }
        scope.launch { Lists.hearts.drop(1).collect { session?.setMediaButtonPreferences(heart()) } }
        scope.launch {
            combine(Sleep.timer, playing) { timer, playing -> timer to playing }.distinctUntilChanged().collectLatest { (timer, playing) ->
                player.pauseAtEndOfMediaItems = timer is Sleep.Timer.Song
                if (timer !is Sleep.Timer.Minutes || !playing) return@collectLatest
                timer.run()
                try {
                    delay(timer.leftMs)
                } finally {                                  // it waits while the music does
                    timer.rest()
                }
                try {
                    for (step in 40 downTo 1) {              // softly
                        player.volume = step / 40f
                        delay(150)
                    }
                    player.pause()
                } finally {                                  // also when it was put off meanwhile
                    player.volume = 1f
                    // Still to play: it was only between two songs, and gets quiet again in the next one.
                    if (!player.playWhenReady) Sleep.timer.compareAndSet(timer, null)
                }
            }
        }
        scope.launch {                                       // go on where it stopped, once the songs are read
            val before = before.await() ?: return@launch
            if (player.mediaItemCount == 0) player.setMediaItems(before.mediaItems, before.startIndex, before.startPositionMs)
        }
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo) = session

    /** The heart beside the buttons on the lock screen and in the notification. */
    private fun heart(): List<CommandButton> {
        val id = player.currentMediaItem?.mediaId?.toLongOrNull() ?: return emptyList()
        val on = id in Lists.hearts.value
        return listOf(
            CommandButton.Builder(if (on) CommandButton.ICON_HEART_FILLED else CommandButton.ICON_HEART_UNFILLED)
                .setCustomIconResId(if (on) R.drawable.heart_full else R.drawable.heart)
                .setDisplayName(getString(if (on) R.string.unlove else R.string.love)).setSessionCommand(HEART).build(),
        )
    }

    /** The app itself, and what belongs to Android: the lock screen, headphones, a watch. */
    private fun ours(who: MediaSession.ControllerInfo) = who.packageName == packageName || who.isTrusted

    /** Android 8 doesn't say who it is: its own lock screen comes like this too, but so could others. */
    private fun unknown(who: MediaSession.ControllerInfo) = who.packageName == MediaSession.ControllerInfo.LEGACY_CONTROLLER_PACKAGE_NAME

    // Any app on the phone may knock here. Without a list to look through, none learns which songs there are.
    private val callback = object : MediaLibrarySession.Callback {
        override fun onConnect(session: MediaSession, controller: MediaSession.ControllerInfo): MediaSession.ConnectionResult {
            if (!ours(controller)) {
                return if (unknown(controller)) MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller).build() else MediaSession.ConnectionResult.reject()
            }
            return MediaSession.ConnectionResult.AcceptedResultBuilder(session, controller).setAvailableSessionCommands(
                MediaSession.ConnectionResult.DEFAULT_SESSION_AND_LIBRARY_COMMANDS.buildUpon().add(HEART).build(),
            ).build()
        }

        override fun onCustomCommand(
            session: MediaSession, controller: MediaSession.ControllerInfo, customCommand: SessionCommand, args: Bundle,
        ): ListenableFuture<SessionResult> {
            val item = player.currentMediaItem
            val id = item?.mediaId?.toLongOrNull()
            if (customCommand != HEART || id == null) return Futures.immediateFuture(SessionResult(SessionError.ERROR_NOT_SUPPORTED))
            Lists.heart(this@PlaybackService, Entry(id, ""))  // its name is added when the app reads the songs
            return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
        }

        // On the way here from a screen, an item loses its address.
        override fun onAddMediaItems(
            mediaSession: MediaSession, controller: MediaSession.ControllerInfo, mediaItems: List<MediaItem>,
        ): ListenableFuture<List<MediaItem>> = Futures.immediateFuture(
            mediaItems.mapNotNull { item ->
                val file = item.requestMetadata.mediaUri         // opened with the app: only the app itself may say so
                val at = item.mediaId.toLongOrNull()?.let(::address)
                    ?: file?.takeIf { controller.packageName == packageName && it.scheme == "content" } ?: return@mapNotNull null
                item.buildUpon().setUri(at).build()
            },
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

        override fun onEvents(player: Player, events: Player.Events) {
            if (events.containsAny(Player.EVENT_MEDIA_ITEM_TRANSITION, Player.EVENT_IS_PLAYING_CHANGED, Player.EVENT_TIMELINE_CHANGED)) widget()
        }

        override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
            Cut.playing(this@PlaybackService, playWhenReady)
            if (reason == Player.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM) Sleep.timer.value = null        // that song was the last one
        }

        override fun onPlaybackStateChanged(playbackState: Int) {
            if (playbackState == Player.STATE_ENDED) Sleep.timer.value = null        // nothing is left to stop
        }

        override fun onIsPlayingChanged(isPlaying: Boolean) {
            playing.value = isPlaying
            if (isPlaying) failures = 0 else if (player.mediaItemCount > 0) memory.savePlace(player)
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            if (mediaItem != null) memory.savePlace(player)
            session?.setMediaButtonPreferences(heart())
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

    private var drawing: Job? = null

    /** The widget, if there is one. A moment later: a new song comes with several changes at once. */
    private fun widget() {
        drawing?.cancel()
        drawing = scope.launch {
            delay(120)
            if (!Widget.there(this@PlaybackService)) return@launch
            val item = player.currentMediaItem ?: return@launch
            val about = item.mediaMetadata
            val playing = player.playWhenReady && player.playbackState != Player.STATE_ENDED && player.playbackState != Player.STATE_IDLE
            val cover = item.localConfiguration?.uri?.let { withContext(Dispatchers.IO) { coverOf(this@PlaybackService, it, 144) } }
            Widget.show(this@PlaybackService, about.title?.toString().orEmpty(), about.artist?.toString().orEmpty(), playing, cover)
        }
    }

    /** The app was swiped away: that closes it, music and all. Going to another app does not. */
    override fun onTaskRemoved(rootIntent: Intent?) {
        pauseAllPlayersAndStopSelf()
    }

    override fun onDestroy() {
        if (player.mediaItemCount > 0) memory.savePlace(player)
        Cut.playing(this, false)
        PlaybackService.player = null
        draw = null
        Sleep.timer.value = null
        Widget.rest(this)
        Sound.save(this)
        scope.cancel()
        session?.release()
        player.release()
        covers.release()
        session = null
        super.onDestroy()
    }

    companion object {
        private const val CHANNEL = "playing"
        private val HEART = SessionCommand("heart", Bundle.EMPTY)

        /** For the app's own screens, on the main thread. null: the service isn't there. */
        var player: ExoPlayer? = null
            private set

        /** Draws the widget anew. null: the service isn't there. */
        var draw: (() -> Unit)? = null
            private set
    }
}
