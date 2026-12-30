package com.kairoscape.sloreba.play

import android.app.ActivityManager
import android.app.ApplicationExitInfo
import android.content.Context
import android.os.Build
import android.os.PowerManager
import android.os.SystemClock
import androidx.core.content.edit

/**
 * Some phones close apps that play in the background, to save power, whatever Android says. Nobody tells the app;
 * it only finds, at the next start, that it was playing and never stopped. Then it can say where to change that.
 */
object Cut {
    private const val AGAIN_MS = 14 * 24 * 3600_000L         // not more often than this

    fun playing(context: Context, yes: Boolean) = store(context).edit {
        if (yes) putLong("playing", SystemClock.elapsedRealtime()) else remove("playing")
    }

    /** Whether the phone cut the music off since the last time this was asked. */
    fun found(context: Context): Boolean {
        val store = store(context)
        val since = store.getLong("playing", -1)
        if (since < 0) return false
        store.edit { remove("playing") }
        if (since > SystemClock.elapsedRealtime()) return false          // the phone was off in between
        if (!byThePhone(context)) return false
        val now = System.currentTimeMillis()
        if (now - store.getLong("told", 0) < AGAIN_MS) return false
        store.edit { putLong("told", now) }
        return true
    }

    private fun byThePhone(context: Context): Boolean {
        val power = context.getSystemService(Context.POWER_SERVICE) as PowerManager
        if (power.isIgnoringBatteryOptimizations(context.packageName)) return false
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) return true
        val last = try {
            context.getSystemService(ActivityManager::class.java).getHistoricalProcessExitReasons(null, 0, 1).firstOrNull()
        } catch (_: RuntimeException) {
            null
        }
        return last == null || last.reason in setOf(          // not when it fell over, was updated or was closed by its owner
            ApplicationExitInfo.REASON_SIGNALED, ApplicationExitInfo.REASON_LOW_MEMORY, ApplicationExitInfo.REASON_OTHER,
            ApplicationExitInfo.REASON_EXCESSIVE_RESOURCE_USAGE, ApplicationExitInfo.REASON_UNKNOWN, ApplicationExitInfo.REASON_FREEZER,
        )
    }

    private fun store(context: Context) = context.getSharedPreferences("cut", Context.MODE_PRIVATE)
}
