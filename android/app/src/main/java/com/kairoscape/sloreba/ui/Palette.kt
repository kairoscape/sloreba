package com.kairoscape.sloreba.ui

import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.round

/**
 * The colours of a theme, worked out exactly as on the computer (src/themes.py): change one, change the other.
 * A test compares the two.
 */
object Colors {
    val KEYS = listOf(
        "accent", "accent2", "background", "background2", "side", "card", "card2", "panel", "glow", "glow2",
        "text", "muted", "accent_text", "play", "error",
    )

    private class Rgb(val r: Double, val g: Double, val b: Double)

    private fun rgb(c: String) = Rgb(part(c, 1), part(c, 3), part(c, 5))
    private fun part(c: String, i: Int) = c.substring(i, i + 2).toInt(16) / 255.0

    private fun two(v: Double, upper: Boolean = true) =
        round(v).toInt().toString(16).padStart(2, '0').let { if (upper) it.uppercase() else it }

    private fun hex(c: Rgb) = "#" + listOf(c.r, c.g, c.b).joinToString("") { two(min(max(it, 0.0), 1.0) * 255) }

    /** Hue, lightness, strength: as Python's colorsys has them. */
    private fun hls(c: Rgb): DoubleArray {
        val most = max(c.r, max(c.g, c.b))
        val least = min(c.r, min(c.g, c.b))
        val l = (least + most) / 2
        if (least == most) return doubleArrayOf(0.0, l, 0.0)
        val span = most - least
        val s = if (l <= .5) span / (most + least) else span / (2 - most - least)
        val rc = (most - c.r) / span
        val gc = (most - c.g) / span
        val bc = (most - c.b) / span
        val h = if (c.r == most) bc - gc else if (c.g == most) 2 + rc - bc else 4 + gc - rc
        return doubleArrayOf((h / 6).mod(1.0), l, s)
    }

    private fun fromHls(h: Double, l: Double, s: Double): Rgb {
        if (s == 0.0) return Rgb(l, l, l)
        val b = if (l <= .5) l * (1 + s) else l + s - l * s
        val a = 2 * l - b
        fun v(hue: Double): Double = hue.mod(1.0).let {
            when {
                it < 1 / 6.0 -> a + (b - a) * it * 6
                it < .5 -> b
                it < 2 / 3.0 -> a + (b - a) * (2 / 3.0 - it) * 6
                else -> a
            }
        }
        return Rgb(v(h + 1 / 3.0), v(h), v(h - 1 / 3.0))
    }

    private fun lightness(c: String) = hls(rgb(c))[1]

    /** The same hue, this light, and at most so strong. */
    private fun tone(c: String, light: Double, most: Double = 1.0): String {
        val (h, _, s) = hls(rgb(c))
        return hex(fromHls(h, min(max(light, 0.0), 1.0), min(s, most)))
    }

    private fun lift(c: String, by: Double) = tone(c, lightness(c) + by)
    private fun glass(c: String, percent: Int) = "#" + two(percent * 2.55, upper = false) + c.substring(1)

    private fun over(top: String, percent: Int, below: Rgb): Rgb {
        val t = rgb(top)
        val k = percent / 100.0
        return Rgb(below.r + (t.r - below.r) * k, below.g + (t.g - below.g) * k, below.b + (t.b - below.b) * k)
    }

    private fun bright(c: Rgb): Double {
        fun v(x: Double) = if (x <= .03928) x / 12.92 else ((x + .055) / 1.055).pow(2.4)
        return .2126 * v(c.r) + .7152 * v(c.g) + .0722 * v(c.b)
    }

    private fun contrast(a: Rgb, b: Rgb): Double {
        val one = bright(a)
        val two = bright(b)
        return (max(one, two) + .05) / (min(one, two) + .05)
    }

    private fun through(v: Double, light: Boolean) =
        if (light) 1 - .42 * (1 - v) / (1 + .35 * (1 - v)) else .62 * v / (1 + .38 * v)

    /** The colour, moved towards white (or black, in light mode) until it reads well on all of these. */
    private fun readable(color: String, on: List<Rgb>, least: Double, light: Boolean): String {
        var at = lightness(color)
        var c = color
        while (on.minOf { contrast(rgb(c), it) } < least && at != (if (light) 0.0 else 1.0)) {
            at = min(max(at + (if (light) -.02 else .02), 0.0), 1.0)
            c = tone(color, at)
        }
        return c
    }

    fun palette(all: Map<String, String>, mode: Map<String, String>, light: Boolean, lightBackground: Boolean): Map<String, String> {
        val given = all + mode
        var accent = given.getValue("accent")
        var accent2 = given["accent2"] ?: accent
        var base = given["background"] ?: tone(accent, .055, .3)
        val at = lightness(base)
        val rest: Map<String, String>
        val solid: String
        val menu: String
        if (light) {
            base = if (lightBackground) tone(base, max(at, .9), .6) else tone(base, .96, .35)
            rest = mapOf(
                "background2" to lift(base, -.045), "side" to "#FFFFFF", "card" to "#FFFFFF", "card2" to "#FFFFFF",
                "panel" to "#FFFFFF", "text" to tone(base, .11, .35), "muted" to tone(base, .36, .18),
                "error" to "#B42318", "play" to tone(base, .11, .35),
            )
            solid = base
            menu = "#FFFFFF"
        } else {
            base = tone(base, min(at, .1), .6)
            rest = mapOf(
                "background2" to lift(base, .03), "side" to lift(base, .04), "card" to lift(base, .11),
                "card2" to lift(base, .07), "panel" to lift(base, .05), "text" to tone(base, .97, .35),
                "muted" to tone(base, .71, .18), "error" to "#FF9C9C", "play" to tone(base, .97, .35),
            )
            solid = lift(base, .035)
            menu = lift(base, if (base != "#000000") .09 else .05)          // black stays black
        }
        val c = (rest + mapOf("glow" to accent, "glow2" to accent2) + given + mapOf("background" to base, "accent2" to accent2)).toMutableMap()
        for (key in listOf("background2", "side", "card", "card2", "panel")) {       // dark stays dark, light light
            val l = lightness(c.getValue(key))
            if (if (light) l < .85 else l > .2) c[key] = tone(c.getValue(key), if (light) .85 else .2, .6)
        }
        fun of(key: String) = c.getValue(key)
        val i = if (light) 1 else 0
        val tint = intArrayOf(57, 58)[i]
        val panes = listOf("side" to intArrayOf(55, 51)[i], "card" to intArrayOf(67, 83)[i], "card2" to intArrayOf(71, 73)[i], "panel" to intArrayOf(56, 61)[i])

        val window = mutableListOf(rgb(of("background")), rgb(of("background2")))
        for (k in listOf("background", "background2")) for (v in listOf(0.0, 1.0)) {
            val t = through(v, light)
            window += over(of(k), tint, Rgb(t, t, t))
        }
        val sheets = panes.flatMap { (k, p) -> window.map { over(of(k), p, it) } } + rgb(solid) + rgb(menu)
        val text = readable(of("text"), sheets, 7.5, light)
        val muted = readable(readable(of("muted"), sheets, 4.9, light), window, 3.6, light)
        accent = readable(accent, sheets, 4.7, light)
        accent2 = readable(accent2, sheets, 3.2, light)
        val inks = listOf(given["accent_text"] ?: "#FFFFFF", "#FFFFFF", tone(of("accent"), .06, .4))
        val onAccent = inks.firstOrNull { x -> min(contrast(rgb(x), rgb(accent)), contrast(rgb(x), rgb(accent2))) >= 4.5 }
            ?: inks.maxBy { contrast(rgb(it), rgb(accent)) }
        val play = of("play")
        val levels = window.map { bright(it) }
        val ink = if (light) text else "#FFFFFF"
        fun pick(dark: Int, lit: Int) = if (light) lit else dark
        return mapOf(
            "most" to (if (light) levels.min() else levels.max()).toString(),
            "canvas_top" to of("background"), "canvas_low" to of("background2"),
            "glow" to glass(of("glow"), pick(15, 12)), "glow_low" to glass(of("glow2"), pick(10, 8)),
            "bg" to solid, "menu" to menu,
            "side" to glass(of("side"), panes[0].second), "hero_top" to glass(of("card"), panes[1].second),
            "hero_low" to glass(of("card2"), panes[2].second), "panel" to glass(of("panel"), panes[3].second),
            "edge" to glass(ink, pick(9, 8)), "rim" to glass("#FFFFFF", pick(17, 95)),
            "line" to glass(ink, pick(13, 12)), "surface_hi" to glass(ink, pick(7, 5)),
            "hover" to glass(ink, pick(11, 8)), "wave_rest" to glass(ink, pick(20, 17)),
            "groove" to glass(ink, pick(14, 13)), "off" to glass(ink, 25), "disabled_text" to glass(muted, 60),
            "text" to text, "muted" to muted, "error" to readable(of("error"), sheets, 4.7, light), "ring" to text,
            "accent" to accent, "accent_far" to accent2, "accent_text" to onAccent,
            "chip_on_bg" to glass(accent, pick(17, 13)), "chip_on_edge" to glass(accent, pick(55, 45)),
            "playing_bg" to glass(accent, pick(12, 10)), "play" to play,
            "play_ink" to listOf("#FFFFFF", if (light) text else of("background")).maxBy { contrast(rgb(it), rgb(play)) },
        )
    }

    /** "#RRGGBB" or "#AARRGGBB" as one number. */
    fun argb(c: String): Int = c.substring(1).toLong(16).let { if (c.length == 7) it or 0xFF000000 else it }.toInt()
}
