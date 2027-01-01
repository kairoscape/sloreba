package com.kairoscape.sloreba.ui

import android.content.Context
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.unit.dp
import androidx.core.content.edit
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONObject

/** A theme file from assets/themes: the same ones as on the computer. */
class Theme(val id: String, val name: String, val scene: String?, private val all: Map<String, String>,
            private val dark: Map<String, String>, private val light: Map<String, String>) {
    private val made = arrayOfNulls<Look>(2)

    fun look(isLight: Boolean): Look = made[if (isLight) 1 else 0] ?: Look(
        "$id/$isLight", isLight, scene, Colors.palette(all, if (isLight) light else dark, isLight, "background" in light),
    ).also { made[if (isLight) 1 else 0] = it }

    companion object {
        const val DEFAULT = "mono"

        fun parse(id: String, text: String): Theme {
            val data = JSONObject(text)
            fun colors(o: JSONObject?) = Colors.KEYS.mapNotNull { k -> o?.optString(k)?.ifEmpty { null }?.let { k to it.uppercase() } }.toMap()
            return Theme(id, data.optString("name", id), data.optString("scene").ifEmpty { null }, colors(data),
                colors(data.optJSONObject("dark")), colors(data.optJSONObject("light")))
        }

        fun of(context: Context, id: String): Theme = parse(id, context.assets.open("themes/$id.json").bufferedReader().use { it.readText() })

        /** The default one first, those that move last. */
        fun all(context: Context): List<Theme> = context.assets.list("themes").orEmpty().filter { it.endsWith(".json") }
            .map { of(context, it.removeSuffix(".json")) }
            .sortedWith(compareBy({ it.id != DEFAULT }, { it.scene != null }, { it.name }))
    }
}

/** Every colour the app draws with. */
@Immutable
class Look(val key: String, val isLight: Boolean, val scene: String?, c: Map<String, String>) {
    private val of = c.filterKeys { it != "most" }.mapValues { Color(Colors.argb(it.value)) }
    val most = c.getValue("most").toFloat()      // the brightest the background may get behind text (light: darkest)
    val canvasTop = of.getValue("canvas_top")
    val canvasLow = of.getValue("canvas_low")
    val glow = of.getValue("glow")
    val glowLow = of.getValue("glow_low")

    /** Black and white, with lines instead of grey areas. */
    val plain = c.getValue("accent") == c.getValue("play") && c.getValue("canvas_top") == c.getValue("canvas_low")
    val menu = if (plain) canvasTop else of.getValue("menu")
    val side = of.getValue("side")
    val heroTop = of.getValue("hero_top")
    val heroLow = of.getValue("hero_low")
    val panel = of.getValue("panel")
    val edge = of.getValue(if (plain) "off" else "edge")
    val line = of.getValue("line")
    val surface = if (plain) Color.Transparent else of.getValue("surface_hi")
    val hover = of.getValue("hover")
    val waveRest = of.getValue("wave_rest")
    val groove = of.getValue("groove")
    val off = of.getValue("off")
    val text = of.getValue("text")
    val muted = of.getValue("muted")
    val accent = of.getValue("accent")
    val accentFar = of.getValue("accent_far")
    val accentText = of.getValue("accent_text")
    val chipOn = of.getValue("chip_on_bg")
    val chipOnEdge = of.getValue("chip_on_edge")
    val playing = of.getValue("playing_bg")
    val play = of.getValue("play")
    val playInk = of.getValue("play_ink")
}

/** What lies on the background: a little lighter than it, or in black and white with a line around it. */
fun Modifier.pane(look: Look, shape: Shape): Modifier =
    clip(shape).background(look.surface).then(if (look.plain) Modifier.border(1.dp, look.off, shape) else Modifier)

val LocalLook = staticCompositionLocalOf<Look> { error("no theme") }

/** Which theme is on, and dark or light. */
class Taste(private val context: Context) {
    private val store = context.getSharedPreferences("look", Context.MODE_PRIVATE)
    val themes: List<Theme> by lazy { Theme.all(context) }              // at the start only the one that is on
    val theme = MutableStateFlow(
        try {
            Theme.of(context, store.getString("theme", null) ?: Theme.DEFAULT)
        } catch (_: java.io.IOException) {                   // it is gone
            Theme.of(context, Theme.DEFAULT)
        },
    )
    val light = MutableStateFlow(store.getBoolean("light", false))

    fun choose(t: Theme) {
        theme.value = t
        store.edit { putString("theme", t.id) }
    }

    fun light(on: Boolean) {
        light.value = on
        store.edit { putBoolean("light", on) }
    }
}
