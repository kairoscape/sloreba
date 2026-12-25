package com.kairoscape.sloreba.sound

/**
 * Which moment of the song is heard after so much sound. While the speed changes that is not one sum, so it
 * keeps what it learnt with every bit that went through.
 */
class Clock {
    private var heard = LongArray(SIZE)          // frames of sound that came out ...
    private var song = DoubleArray(SIZE)         // ... and how far into the song that is
    private var first = 0
    private var count = 0

    fun clear() {
        first = 0
        count = 0
        note(0, 0.0)
    }

    fun note(heardFrames: Long, songFrames: Double) {
        if (count == SIZE) {
            first = (first + 1) % SIZE
            count--
        }
        val at = (first + count++) % SIZE
        heard[at] = heardFrames
        song[at] = songFrames
    }

    /** Asked for times that only ever go up, so what is behind is let go. */
    fun songAt(frames: Double): Double {
        while (count > 2 && heard[(first + 1) % SIZE] <= frames) {
            first = (first + 1) % SIZE
            count--
        }
        if (count == 0) return frames
        val a = first
        if (count == 1 || frames <= heard[a]) return song[a]
        val b = (first + 1) % SIZE
        val span = (heard[b] - heard[a]).toDouble()
        if (span <= 0) return song[b]
        return song[a] + (song[b] - song[a]) * ((frames - heard[a]) / span).coerceIn(0.0, 1.0)
    }

    private companion object {
        const val SIZE = 512                     // a bit is 20 to 90 ms, and what waits to be heard is 1 or 2 s
    }
}
