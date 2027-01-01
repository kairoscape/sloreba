package com.kairoscape.sloreba.sound

import android.content.Context
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** Everything that can be set about the sound, in the same units as on the computer (src/dsp.py). */
data class Params(
    val speed: Float = 1f,                  // 0.75 = "slowed"
    val pitch: Float = 0f,                  // semitones, independent of speed
    val keepPitch: Boolean = true,          // false = vinyl style: slower also sounds deeper
    val reverb: Float = 0f,                 // 0..1
    val bass: Float = 0f,                   // 0..1
    val underwater: Boolean = false,
    val telephone: Boolean = false,
    val eightD: Boolean = false,
)

const val MOST_BASS_DB = 15f

fun Params.toJson(): JSONObject = JSONObject().put("speed", speed.toDouble()).put("pitch", pitch.toDouble()).put("keep", keepPitch)
    .put("reverb", reverb.toDouble()).put("bass", bass.toDouble()).put("underwater", underwater).put("telephone", telephone).put("8d", eightD)

fun params(o: JSONObject) = Params(
    o.optDouble("speed", 1.0).toFloat().coerceIn(.5f, 2f), o.optDouble("pitch", 0.0).toFloat().coerceIn(-12f, 12f), o.optBoolean("keep", true),
    o.optDouble("reverb", 0.0).toFloat().coerceIn(0f, 1f), o.optDouble("bass", 0.0).toFloat().coerceIn(0f, 1f),
    o.optBoolean("underwater"), o.optBoolean("telephone"), o.optBoolean("8d"),
)

val PRESETS = listOf(
    "Original" to Params(),
    "Slowed + Reverb" to Params(speed = .85f, reverb = .40f, bass = 4 / 15f),
    "Deep Slowed" to Params(speed = .75f, reverb = .35f, bass = .67f),
    "Nightcore" to Params(speed = 1.30f, pitch = 5f),
    "8D Slowed" to Params(speed = .85f, reverb = .35f, bass = 4 / 15f, eightD = true),
    "Underwater" to Params(speed = .85f, reverb = .30f, bass = .33f, underwater = true),
)

/** The sound as it is set now: one for the whole app. The screens change it, the player follows. */
object Sound {
    private val state = MutableStateFlow(Params())
    val params: StateFlow<Params> = state.asStateFlow()
    private var loaded = false

    private val own = MutableStateFlow<List<Pair<String, Params>>>(emptyList())
    /** Sounds the owner made and gave a name. */
    val mine: StateFlow<List<Pair<String, Params>>> = own.asStateFlow()

    fun keep(context: Context, name: String) = mine(context, own.value.filter { it.first != name } + (name to state.value))
    fun forget(context: Context, name: String) = mine(context, own.value.filter { it.first != name })

    private fun mine(context: Context, all: List<Pair<String, Params>>) {
        own.value = all
        store(context).edit { putString("mine", JSONArray().apply { for ((name, p) in all) put(p.toJson().put("name", name)) }.toString()) }
    }

    fun set(p: Params) {
        state.value = p
    }

    fun load(context: Context) {
        if (loaded) return
        loaded = true
        val s = store(context)
        // Slowed is what this app is for: that is how the very first song plays. "Original" is one tap away.
        state.value = if (!s.contains("speed")) PRESETS[1].second else Params(
            s.getFloat("speed", 1f).coerceIn(.5f, 2f), s.getFloat("pitch", 0f).coerceIn(-12f, 12f),
            s.getBoolean("keep", true), s.getFloat("reverb", 0f).coerceIn(0f, 1f), s.getFloat("bass", 0f).coerceIn(0f, 1f),
            s.getBoolean("underwater", false), s.getBoolean("telephone", false), s.getBoolean("8d", false),
        )
        own.value = try {
            JSONArray(s.getString("mine", "[]")).let { a -> (0 until a.length()).map { a.getJSONObject(it).run { getString("name") to params(this) } } }
        } catch (_: JSONException) {
            emptyList()
        }
    }

    fun save(context: Context) {
        val p = state.value
        store(context).edit {
            putFloat("speed", p.speed).putFloat("pitch", p.pitch).putBoolean("keep", p.keepPitch)
            putFloat("reverb", p.reverb).putFloat("bass", p.bass).putBoolean("underwater", p.underwater)
            putBoolean("telephone", p.telephone).putBoolean("8d", p.eightD)
        }
    }

    private fun store(context: Context) = context.getSharedPreferences("sound", Context.MODE_PRIVATE)
}
