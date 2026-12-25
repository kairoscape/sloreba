package com.kairoscape.sloreba

import com.kairoscape.sloreba.ui.Colors
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

/** The themes look the same as on the computer (android/tools/palettes.py wrote down how that is). */
class PaletteTest {
    private fun colors(o: JSONObject?) = Colors.KEYS.mapNotNull { k -> o?.optString(k)?.ifEmpty { null }?.let { k to it.uppercase() } }.toMap()

    @Test fun sameAsOnTheComputer() {
        val computer = JSONObject(javaClass.getResource("/palettes.json")!!.readText())
        assertEquals(20, computer.length())
        for (key in computer.keys()) {
            val (id, mode) = key.split('/')
            val theme = JSONObject(File("../../assets/themes/$id.json").readText())
            val light = mode == "light"
            val mine = Colors.palette(colors(theme), colors(theme.optJSONObject(mode)), light, theme.optJSONObject("light")?.has("background") == true)
            val there = computer.getJSONObject(key)
            assertEquals(key, there.keys().asSequence().toSet(), mine.keys)
            for (name in there.keys()) {
                if (name == "most") assertEquals("$key $name", there.getDouble(name), mine.getValue(name).toDouble(), 1e-9)
                else assertEquals("$key $name", there.getString(name), mine[name])
            }
        }
    }
}
