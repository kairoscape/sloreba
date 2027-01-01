package com.kairoscape.sloreba.play

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.view.View
import android.widget.RemoteViews
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.kairoscape.sloreba.library.coverOf
import com.kairoscape.sloreba.MainActivity
import com.kairoscape.sloreba.R
import java.util.concurrent.CancellationException
import java.util.concurrent.ExecutionException
import kotlin.concurrent.thread

/** The small player on the home screen. */
class Widget : AppWidgetProvider() {
    override fun onUpdate(context: Context, manager: AppWidgetManager, ids: IntArray) {
        // The player draws it, if it has a song; else what played last.
        if (PlaybackService.player?.currentMediaItem != null) PlaybackService.draw?.invoke() else rest(context)
    }

    override fun onReceive(context: Context, intent: Intent) {
        val what = intent.action
        if (what != PLAY && what != NEXT && what != BACK) return super.onReceive(context, intent)
        val app = context.applicationContext
        if (!Memory(app).something()) return open(app)
        val done = goAsync()
        val coming = MediaController.Builder(app, SessionToken(app, ComponentName(app, PlaybackService::class.java))).buildAsync()
        coming.addListener({
            val p = try {
                coming.get()
            } catch (_: ExecutionException) {                // the service didn't answer
                null
            } catch (_: CancellationException) {
                null
            }
            if (p != null) {
                when (what) {
                    NEXT -> p.seekToNextMediaItem()
                    BACK -> p.seekToPrevious()
                    else -> if (p.playWhenReady && p.playbackState == Player.STATE_READY) p.pause() else {
                        if (p.playbackState == Player.STATE_IDLE && p.mediaItemCount > 0) p.prepare()
                        p.play()                             // with nothing in it yet, it goes on where it stopped
                    }
                }
                p.release()
            }
            done.finish()
        }, app.mainExecutor())
    }

    private fun open(app: Context) = try {
        app.startActivity(Intent(app, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (_: RuntimeException) {                          // not from here, says this phone
    }

    companion object {
        private const val PLAY = "com.kairoscape.sloreba.PLAY"
        private const val NEXT = "com.kairoscape.sloreba.NEXT"
        private const val BACK = "com.kairoscape.sloreba.BACK"

        fun there(context: Context): Boolean = manager(context)?.getAppWidgetIds(ComponentName(context, Widget::class.java))?.isNotEmpty() == true

        /** Whether the home screen takes a widget from here, and has none yet. */
        fun canPin(context: Context): Boolean = manager(context)?.isRequestPinAppWidgetSupported == true && !there(context)

        fun pin(context: Context) = try {
            manager(context)?.requestPinAppWidget(ComponentName(context, Widget::class.java), null, null)
        } catch (_: IllegalStateException) {                 // the app isn't in front any more
            null
        }

        @Volatile private var drawn = 0                      // so that a slow rest() doesn't draw over what came after it

        fun show(context: Context, title: String, artist: String, playing: Boolean, cover: Bitmap?) {
            drawn++
            val manager = manager(context) ?: return
            fun send(what: String) = PendingIntent.getBroadcast(
                context, 0, Intent(context, Widget::class.java).setAction(what), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
            )
            val views = RemoteViews(context.packageName, R.layout.widget).apply {
                setTextViewText(R.id.title, title.ifEmpty { context.getString(R.string.app_name) })
                setTextViewText(R.id.artist, if (title.isEmpty()) context.getString(R.string.nothing_yet) else artist)
                setViewVisibility(R.id.artist, if (title.isNotEmpty() && artist.isEmpty()) View.GONE else View.VISIBLE)
                setImageViewResource(R.id.play, if (playing) R.drawable.widget_pause else R.drawable.widget_play)
                setContentDescription(R.id.play, context.getString(if (playing) R.string.pause else R.string.play))
                if (cover != null) setImageViewBitmap(R.id.cover, cover) else setImageViewResource(R.id.cover, R.drawable.widget_snail)
                setOnClickPendingIntent(R.id.play, send(PLAY))
                setOnClickPendingIntent(R.id.next, send(NEXT))
                setOnClickPendingIntent(R.id.back, send(BACK))
                setOnClickPendingIntent(
                    android.R.id.background,
                    PendingIntent.getActivity(context, 0, Intent(context, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT),
                )
            }
            try {
                manager.updateAppWidget(ComponentName(context, Widget::class.java), views)
            } catch (_: RuntimeException) {                  // the home screen of this phone doesn't take it
            }
        }

        /** What played last, with its cover, and a button to go on. */
        fun rest(context: Context) {
            val app = context.applicationContext
            if (!there(app)) return
            val turn = drawn
            thread {
                val memory = Memory(app)
                val cover = memory.song?.let { coverOf(app, it, 144) }
                if (turn == drawn) show(app, memory.title, memory.artist, false, cover)
            }
        }

        private fun manager(context: Context): AppWidgetManager? = AppWidgetManager.getInstance(context)        // null where there are no widgets
    }
}

private fun Context.mainExecutor() = androidx.core.content.ContextCompat.getMainExecutor(this)
