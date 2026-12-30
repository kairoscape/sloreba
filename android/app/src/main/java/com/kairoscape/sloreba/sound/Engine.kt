package com.kairoscape.sloreba.sound

import java.nio.ByteBuffer

/** The sound engine, in C++: see src/main/cpp/engine.h. For one thread only. */
class Engine private constructor(val sampleRate: Int, private var handle: Long) {

    fun set(p: Params) = set(handle, p.speed, p.pitch, p.keepPitch, p.reverb, p.bass, p.underwater, p.telephone, p.eightD)

    /** 16-bit sound from a direct buffer, from its position on. Returns how many frames of sound are ready. */
    fun feed(buffer: ByteBuffer, frames: Int, channels: Int): Int = feed(handle, buffer, buffer.position(), frames, channels)

    /** Nothing follows: let out what is inside, and the reverb. */
    fun finish(ringSeconds: Float): Int = finish(handle, ringSeconds)
    fun read(into: ByteBuffer, frames: Int) = read(handle, into, frames)
    fun reset() = reset(handle)

    /** Frames of the song that went in but are not in what came out yet. */
    val inside: Double get() = inside(handle)

    fun release() {
        if (handle != 0L) destroy(handle)
        handle = 0
    }

    companion object {
        /** Not on a phone it wasn't built for, or when the app was copied there without this part. */
        val works: Boolean = try {
            System.loadLibrary("sloreba")
            true
        } catch (_: UnsatisfiedLinkError) {
            false
        }

        /** null: there is no engine here, and songs play as they are. */
        fun of(sampleRate: Int): Engine? = if (works) create(sampleRate).takeIf { it != 0L }?.let { Engine(sampleRate, it) } else null

        @JvmStatic private external fun create(sampleRate: Int): Long
        @JvmStatic private external fun destroy(handle: Long)
        @JvmStatic private external fun set(
            handle: Long, speed: Float, pitch: Float, keepPitch: Boolean, reverb: Float, bass: Float,
            underwater: Boolean, telephone: Boolean, eightD: Boolean,
        )
        @JvmStatic private external fun feed(handle: Long, buffer: ByteBuffer, offset: Int, frames: Int, channels: Int): Int
        @JvmStatic private external fun finish(handle: Long, ringSeconds: Float): Int
        @JvmStatic private external fun read(handle: Long, buffer: ByteBuffer, frames: Int)
        @JvmStatic private external fun reset(handle: Long)
        @JvmStatic private external fun inside(handle: Long): Double
    }
}
