package com.kairoscape.sloreba.ui

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Path
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import androidx.compose.ui.graphics.toArgb
import java.util.Random
import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Moving backgrounds, as on the computer (src/scenes.py): rain on a window, snow, fireflies, a night sky.
 * The picture is painted once; after that only a few small things move.
 * All sizes are in dp.
 */
class Scene(private val name: String, private val look: Look) {
    /** Milliseconds from one picture to the next: what moves slowly needs fewer. */
    val frame: Long = mapOf("rain" to 42L, "snow" to 50L, "fireflies" to 66L, "stars" to 84L).getValue(name)

    private val light = look.isLight
    private val accent = look.accent.toArgb()
    private val accentFar = look.accentFar.toArgb()
    private val rnd = Random()
    private var things: List<Thing> = emptyList()
    private var wide = 0f
    private var high = 0f
    private val drawings = HashMap<String, Bitmap>()
    private val copy = Paint(Paint.FILTER_BITMAP_FLAG)
    private val place = RectF()

    fun move(dt: Float, w: Float, h: Float) {
        if (w != wide || h != high) cast(w, h)
        for (t in things) t.move(dt, w, h)
    }

    private fun cast(w: Float, h: Float) {
        wide = w
        high = h
        val room = min(3f, w * h / 800_000f)
        fun some(count: Int, make: () -> Thing) = List(max(1, (count * room).roundToInt())) { make() }
        things = when (name) {
            "rain" -> some(26) { Drop(w, h) } + some(26) { Streak(w, h) }
            "snow" -> some(110) { Flake(w, h) }
            "fireflies" -> some(30) { Firefly(w, h) }
            else -> some(46) { Star(w, h) } + Shooting(w, h)
        }
    }

    fun draw(c: Canvas) {
        for (t in things) {
            t.look()
            if (t.strong <= .02f) continue
            copy.alpha = (t.strong * 255).roundToInt().coerceIn(0, 255)
            place.set(t.px, t.py, t.px + t.pw, t.py + t.ph)
            c.drawBitmap(drawings.getOrPut(t.kind) { drawing(t.kind) }, null, place, copy)
        }
    }

    // --- what moves ------------------------------------------------------------------------
    private fun between(a: Float, b: Float) = a + rnd.nextFloat() * (b - a)
    private fun <T> any(vararg of: T): T = of[rnd.nextInt(of.size)]

    private abstract inner class Thing(val kind: String, w: Float, h: Float) {
        var x = between(0f, w)
        var y = between(0f, h)
        var strong = 1f
        var px = 0f
        var py = 0f
        var pw = 0f
        var ph = 0f

        abstract fun move(dt: Float, w: Float, h: Float)
        abstract fun look()
        fun at(strong: Float, x: Float, y: Float, w: Float, h: Float) {
            this.strong = strong
            px = x; py = y; pw = w; ph = h
        }
    }

    /** Runs down the glass, stops, and runs on, with a wet trail behind it. */
    private inner class Drop(w: Float, h: Float) : Thing("drop", w, h) {
        private var r = any(3f, 3.6f, 4.4f, 5.6f)
        private var v = 0f
        private var goal = 0f
        private var wait = between(0f, 4f)

        override fun move(dt: Float, w: Float, h: Float) {
            wait -= dt
            if (wait <= 0) {
                val runs = goal == 0f
                goal = if (runs) between(50f, 230f) else 0f
                wait = if (runs) between(.5f, 1.8f) else between(.6f, 4f)
            }
            v += (goal - v) * min(1f, dt * 5)
            if (goal == 0f && v < 4) v = 0f
            y += v * dt
            if (y - 70 > h) {
                x = between(0f, w); y = -10f; r = any(3f, 3.6f, 4.4f, 5.6f)
            }
        }

        override fun look() {
            val tail = r * 3 + min(60f, v * .35f)
            at(1f, x - r, y - tail, r * 2, tail + r)
        }
    }

    /** Rain that falls behind the glass. */
    private inner class Streak(w: Float, h: Float) : Thing("streak", w, h) {
        private val far = any(.45f, .6f, .8f, 1f)

        override fun move(dt: Float, w: Float, h: Float) {
            y += 820 * far * dt
            if (y > h + 40) {
                x = between(0f, w); y = between(-200f, -40f)
            }
        }

        override fun look() = at(.55f * far, x, y, 1.6f, 46 * far)
    }

    private inner class Flake(w: Float, h: Float) : Thing("flake", w, h) {
        private val r = any(1.3f, 1.6f, 2f, 2.6f, 3.6f, 5f)
        private var turn = between(0f, 6f)
        private var x0 = x

        override fun move(dt: Float, w: Float, h: Float) {
            y += (14 + r * 9) * dt
            turn += dt * .8f
            if (y - 8 > h) {
                x0 = between(0f, w); y = -8f
            }
            x = x0 + sin(turn) * (6 + r * 3)
        }

        override fun look() = at(if (r < 3) .9f else .5f, x - r, y - r, r * 2, r * 2)
    }

    private inner class Firefly(w: Float, h: Float) : Thing("firefly", w, h) {
        private var way = between(0f, 6.3f)
        private var pulse = between(0f, 6.3f)
        private val speed = between(.5f, 1.3f)

        init {
            y = h * between(.1f, 1f)
        }

        override fun move(dt: Float, w: Float, h: Float) {
            way += rnd.nextGaussian().toFloat() * 1.6f * sqrt(dt)
            pulse += dt * speed
            x += cos(way) * 20 * dt
            y += sin(way) * 14 * dt
            if (!(x > -20 && x < w + 20 && y > 0 && y < h + 20)) way = atan2(h * .6f - y, w / 2 - x)
        }

        override fun look() = at(max(0f, sin(pulse)).pow(1.5f), x - 13, y - 13, 26f, 26f)
    }

    /** Twinkles where it is. */
    private inner class Star(w: Float, h: Float) : Thing("star", w, h) {
        private val r = between(2.6f, 5f)
        private var pulse = between(0f, 6.3f)
        private val speed = between(.6f, 1.9f)

        override fun move(dt: Float, w: Float, h: Float) {
            pulse += dt * speed
        }

        override fun look() = at(.25f + .75f * (.5f + .5f * sin(pulse)), x - r, y - r, r * 2, r * 2)
    }

    /** Now and then one falls. */
    private inner class Shooting(w: Float, h: Float) : Thing("shooting", w, h) {
        private var wait = between(3f, 12f)
        private var t = 1f

        override fun move(dt: Float, w: Float, h: Float) {
            if (t < 1) {
                t += dt * 1.5f
                x += 620 * dt
                y += 250 * dt
                return
            }
            wait -= dt
            if (wait <= 0) {
                wait = between(9f, 26f); t = 0f
                x = between(0f, w * .7f); y = between(0f, h * .4f)
            }
        }

        override fun look() = at(sin(PI.toFloat() * min(t, 1f)), x, y, 110f, 46f)
    }

    // --- each kind of thing is drawn once, large ---------------------------------------------
    private fun drawing(kind: String): Bitmap {
        val (w, h) = when (kind) {
            "drop" -> 10 to 40
            "streak" -> 2 to 40
            "shooting" -> 110 to 46
            else -> 20 to 20
        }
        val image = Bitmap.createBitmap(w * DRAWN, h * DRAWN, Bitmap.Config.ARGB_8888)
        val c = Canvas(image)
        c.scale(DRAWN.toFloat(), DRAWN.toFloat())
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        when (kind) {
            "drop" -> {
                val ink = if (light) rgb(80, 105, 135) else rgb(205, 225, 250)
                p.shader = LinearGradient(0f, 0f, 0f, 34f, ink and 0xFFFFFF, faint(ink, if (light) 70 else 60), Shader.TileMode.CLAMP)
                c.drawRoundRect(3.2f, 0f, 6.8f, 36f, 1.8f, 1.8f, p)
                bead(c, 5f, 35f, 4.5f, 1.25f)
                p.shader = null
                p.color = faint(WHITE, 210)
                c.drawCircle(3.7f, 33.1f, .9f, p)
            }
            "streak" -> {
                val ink = if (light) rgb(70, 95, 130) else rgb(190, 215, 250)
                p.shader = LinearGradient(0f, 0f, 0f, 40f, intArrayOf(ink and 0xFFFFFF, faint(ink, 120), ink and 0xFFFFFF),
                    floatArrayOf(0f, .8f, 1f), Shader.TileMode.CLAMP)
                c.drawRect(0f, 0f, 2f, 40f, p)
            }
            "flake" -> glow(c, 10f, 10f, 10f, if (light) faint(rgb(96, 130, 178), 235) else faint(rgb(240, 246, 255), 220), .45f)
            "firefly" -> {
                glow(c, 10f, 10f, 10f, faint(accent, 191))
                p.color = if (light) accent else rgb(255, 251, 224)
                c.drawCircle(10f, 10f, 1.25f, p)
            }
            "star" -> {
                val ink = if (light) accent else WHITE
                glow(c, 10f, 10f, 9f, faint(ink, 140))
                p.color = ink
                c.drawCircle(10f, 10f, 2.6f, p)
            }
            else -> {
                p.shader = LinearGradient(0f, 0f, 108f, 44f, WHITE and 0xFFFFFF, faint(if (light) accent else WHITE, 230), Shader.TileMode.CLAMP)
                p.strokeWidth = 1.6f
                p.strokeCap = Paint.Cap.ROUND
                c.drawLine(1f, 1f, 108f, 44f, p)
            }
        }
        return image
    }

    /** A drop on glass shows the world upside down: dark above, bright below. */
    private fun bead(c: Canvas, x: Float, y: Float, r: Float, strength: Float) {
        fun a(v: Int) = (v * strength).roundToInt().coerceAtMost(255)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        p.shader = if (light) LinearGradient(x, y - r, x, y + r, faint(rgb(70, 90, 115), a(80)), faint(WHITE, a(230)), Shader.TileMode.CLAMP)
        else LinearGradient(x, y - r, x, y + r, intArrayOf(faint(0, a(110)), faint(rgb(150, 175, 205), a(50)), faint(rgb(215, 232, 255), a(150))),
            floatArrayOf(0f, .5f, 1f), Shader.TileMode.CLAMP)
        c.drawOval(x - r * .92f, y - r * 1.08f, x + r * .92f, y + r * 1.08f, p)
    }

    /** A soft round light. flat: how much of it is evenly bright, as a light out of focus is. */
    private fun glow(c: Canvas, x: Float, y: Float, r: Float, color: Int, flat: Float = 0f) {
        val a = color ushr 24
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        p.shader = RadialGradient(x, y, r, intArrayOf(color, if (flat > 0) color else faint(color, (a * .35f).roundToInt()), color and 0xFFFFFF),
            floatArrayOf(0f, if (flat > 0) flat else .4f, 1f), Shader.TileMode.CLAMP)
        c.drawCircle(x, y, r, p)
    }

    // --- the picture that stands still -----------------------------------------------------
    /** Never too bright (or dark) for text. Takes a moment: not for the main thread. */
    fun still(widthPx: Int, heightPx: Int, dpr: Float): Bitmap {
        val w = widthPx / dpr
        val h = heightPx / dpr
        val r = Random(name.hashCode().toLong())             // the same picture every time
        val small = Bitmap.createBitmap(ceil(w / SOFT).toInt(), ceil(h / SOFT).toInt(), Bitmap.Config.ARGB_8888)
        Canvas(small).let { c ->
            c.scale(1f / SOFT, 1f / SOFT)
            val base = Paint().apply {
                shader = LinearGradient(0f, 0f, 0f, h, look.canvasTop.toArgb(), look.canvasLow.toArgb(), Shader.TileMode.CLAMP)
            }
            c.drawRect(0f, 0f, w + SOFT, h + SOFT, base)
            soft(c, w, h, r)
        }
        within(small)
        val image = Bitmap.createBitmap(widthPx, heightPx, Bitmap.Config.ARGB_8888)
        val c = Canvas(image)
        c.scale(dpr, dpr)
        c.drawBitmap(small, null, RectF(0f, 0f, small.width * SOFT.toFloat(), small.height * SOFT.toFloat()), Paint(Paint.FILTER_BITMAP_FLAG or Paint.DITHER_FLAG))
        small.recycle()
        sharp(c, w, h, r)
        return image
    }

    private fun within(image: Bitmap) {
        val a = IntArray(image.width * image.height)
        image.getPixels(a, 0, image.width, 0, 0, image.width, image.height)
        val most = if (light) look.most else look.most * .8f
        for (i in a.indices) {
            var r = (a[i] shr 16 and 255) / 255f
            var g = (a[i] shr 8 and 255) / 255f
            var b = (a[i] and 255) / 255f
            val bright = .2126f * r.pow(2.2f) + .7152f * g.pow(2.2f) + .0722f * b.pow(2.2f)
            if (light) {
                val k = ((most - bright) / max(1 - bright, 1e-4f)).coerceIn(0f, 1f).pow(.8f)
                r += (1 - r) * k; g += (1 - g) * k; b += (1 - b) * k
            } else if (bright > most) {
                val k = (most / bright).pow(1 / 2.2f)
                r *= k; g *= k; b *= k
            }
            a[i] = rgb((r * 255).roundToInt(), (g * 255).roundToInt(), (b * 255).roundToInt())
        }
        image.setPixels(a, 0, image.width, 0, 0, image.width, image.height)
    }

    private fun soft(c: Canvas, w: Float, h: Float, rnd: Random) {
        fun u(a: Float, b: Float) = a + rnd.nextFloat() * (b - a)
        fun tint(color: Int, alpha: Float) = faint(color, (alpha * 255).roundToInt())
        val wide = max(w, h * .7f)                           // a phone is narrow: lights as large as on a window
        when (name) {
            "rain" -> {                                      // the lights of a city, out of focus behind the glass
                val lamps = intArrayOf(accent, accentFar, rgb(255, 180, 94), rgb(255, 138, 92), rgb(255, 217, 160))
                for ((x, y, s) in listOf(Triple(.2f, .75f, .3f), Triple(.62f, .6f, .34f), Triple(.95f, .8f, .28f))) {
                    glow(c, x * w, y * h, s * wide, tint(if (s < .33f) rgb(255, 163, 92) else accent, .13f))
                }
                repeat((w * h / 13000).roundToInt()) {
                    val y = h * (.62f + rnd.nextGaussian().toFloat() * .2f).coerceIn(0f, 1f)
                    val r = u(9f, 30f) * if (rnd.nextFloat() < .2f) 1.6f else 1f
                    glow(c, u(0f, w), y, r, tint(lamps[rnd.nextInt(lamps.size)], u(.06f, .34f)), .5f)
                }
            }
            "snow" -> repeat(9) {
                glow(c, u(0f, w), u(0f, h), u(.2f, .42f) * wide, tint(if (rnd.nextBoolean()) accent else accentFar, .12f))
            }
            "fireflies" -> repeat(7) { glow(c, u(0f, w), u(.3f, 1f) * h, u(.16f, .36f) * wide, tint(accent, .09f)) }
            else -> for (i in 0 until 26) {                  // the milky way, across a corner
                val t = i / 25f
                glow(c, w * (.05f + .95f * t), h * (.95f - .85f * t) + rnd.nextGaussian().toFloat() * .05f * h, u(.1f, .22f) * wide,
                    tint(if (rnd.nextBoolean()) accent else accentFar, .05f))
            }
        }
    }

    private fun sharp(c: Canvas, w: Float, h: Float, rnd: Random) {
        fun u(a: Float, b: Float) = a + rnd.nextFloat() * (b - a)
        val p = Paint(Paint.ANTI_ALIAS_FLAG)
        when (name) {
            "rain" -> {                                      // small drops that stay where they are
                val sizes = FloatArray(8) { .8f } + FloatArray(8) { 1.1f } + FloatArray(5) { 1.6f } + FloatArray(3) { 2.3f } + 3.2f
                repeat((w * h / 750).roundToInt()) { bead(c, u(0f, w), u(0f, h), sizes[rnd.nextInt(sizes.size)], u(.35f, .95f)) }
            }
            "snow" -> for ((depth, alpha) in listOf(.82f to .03f, .88f to .045f, .94f to .05f)) {
                val hill = Path()
                val a = u(0f, 6f)
                val b = u(.6f, 1.3f)
                hill.moveTo(0f, h)
                for (i in 0..40) hill.lineTo(w * i / 40, h * (depth + .035f * sin(a + b * 6 * i / 40) + .012f * sin(a * 2 + i / 3f)))
                hill.lineTo(w, h)
                p.color = faint(if (light) rgb(157, 180, 207) else rgb(220, 233, 255), (alpha * 255).roundToInt())
                c.drawPath(hill, p)
            }
            "fireflies" -> repeat((w / 5).roundToInt()) {
                val x = u(-10f, w)
                val high = u(.05f, .24f) * h
                val lean = u(-26f, 26f)
                val blade = Path()
                blade.moveTo(x, h)
                blade.quadTo(x + lean * .3f, h - high * .6f, x + lean, h - high)
                blade.quadTo(x + lean * .3f + 3, h - high * .6f, x + 4, h)
                p.color = faint(if (light) rgb(53, 81, 63) else 0, (u(.10f, .4f) * (if (light) .5f else 1f) * 255).roundToInt())
                c.drawPath(blade, p)
            }
            else -> repeat((w * h / 1500).roundToInt()) {
                p.color = faint(if (light) rgb(81, 97, 138) else WHITE, (u(.12f, .6f) * 255).roundToInt())
                val sizes = floatArrayOf(.4f, .5f, .6f, .8f, 1.1f)
                c.drawCircle(u(0f, w), u(0f, h), sizes[rnd.nextInt(sizes.size)], p)
            }
        }
    }

    private companion object {
        const val DRAWN = 4                      // times the size the drawings are made at
        const val SOFT = 4                       // the soft lights are painted this many times smaller
        const val WHITE = -1

        fun rgb(r: Int, g: Int, b: Int) = 255 shl 24 or (r shl 16) or (g shl 8) or b
        fun faint(color: Int, alpha: Int) = color and 0xFFFFFF or (alpha.coerceIn(0, 255) shl 24)
    }
}
