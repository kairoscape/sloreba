package com.kairoscape.sloreba.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.size
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Fill
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.unit.Dp

/** The computer's line icons (src/widgets.py), on a square of 24 by 24. */
enum class Icon(private val lines: String) {
    Shuffle("M3 7h3.5c1.6 0 2.8.7 3.7 2l3.6 6c.9 1.3 2.1 2 3.7 2H21M3 17h3.5c1.6 0 2.8-.7 3.7-2l.3-.5M13.5 9.5l.3-.5c.9-1.3 2.1-2 3.7-2H21M18 4l3 3-3 3M18 14l3 3-3 3"),
    Repeat("M4 11V9.5A3.5 3.5 0 0 1 7.5 6H20M17 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H4M7 21l-3-3 3-3"),
    RepeatOne("M4 11V9.5A3.5 3.5 0 0 1 7.5 6H20M17 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H4M7 21l-3-3 3-3M11 10.5l1.5-1v5"),
    Close("M6 6l12 12M18 6L6 18"),
    Folder("M3 18V7a2 2 0 0 1 2-2h4l2.5 2.5H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"),
    Sun("M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"),
    Moon("M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"),
    Settings(
        "M10.46 5.58L10.78 2.88L13.22 2.88L13.54 5.58L15.45 6.37L17.58 4.69L19.31 6.42L17.63 8.55L18.42 10.46L21.12 10.78L21.12 13.22" +
            "L18.42 13.54L17.63 15.45L19.31 17.58L17.58 19.31L15.45 17.63L13.54 18.42L13.22 21.12L10.78 21.12L10.46 18.42L8.55 17.63" +
            "L6.42 19.31L4.69 17.58L6.37 15.45L5.58 13.54L2.88 13.22L2.88 10.78L5.58 10.46L6.37 8.55L4.69 6.42L6.42 4.69L8.55 6.37z" +
            "M12 9.2a2.8 2.8 0 1 0 0 5.6a2.8 2.8 0 0 0 0-5.6z",
    ),
    Sliders("M3 8h10M17 8h4M15 6a2 2 0 1 0 0 4a2 2 0 0 0 0-4zM3 16h4M11 16h10M9 14a2 2 0 1 0 0 4a2 2 0 0 0 0-4z"),
    Heart("M12 20.3C7 16.4 3.2 13.1 3.2 9.2A4.7 4.7 0 0 1 7.9 4.5c1.7 0 3.2.9 4.1 2.3.9-1.4 2.4-2.3 4.1-2.3A4.7 4.7 0 0 1 20.8 9.2c0 3.9-3.8 7.2-8.8 11.1z"),
    Down("M6.5 9.5l5.5 5.5 5.5-5.5"),
    Handle("M5 9h14M5 15h14"),
    More("M12 5.4a.6 .6 0 1 0 0 1.2a.6 .6 0 0 0 0-1.2zM12 11.4a.6 .6 0 1 0 0 1.2a.6 .6 0 0 0 0-1.2zM12 17.4a.6 .6 0 1 0 0 1.2a.6 .6 0 0 0 0-1.2z"),
    Queue("M4 6.5h16M4 12h16M4 17.5h9"),
    Lyrics("M5 4.500h14a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8l-4.500 4v-4H5a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2zM7.500 8.800h9M7.500 12.200h5.500"),
    Plus("M12 5v14M5 12h14"),
    Person("M12 4a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM4.5 20c.8-3.6 3.800-5.500 7.500-5.500s6.700 1.900 7.500 5.500"),
    Disc("M12 3.5a8.500 8.500 0 1 0 0 17a8.500 8.500 0 0 0 0-17zM12 9.700a2.300 2.300 0 1 0 0 4.600a2.300 2.300 0 0 0 0-4.600z"),
    Share("M12 15V4M8 7.500l4-4 4 4M5 13v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5"),
    Pen("M5 19l1-4L16.500 4.500l3 3L9 18z"),
    Bin("M5 7h14M9.500 7V4.500h5V7M7 7l.8 12.500h8.400L17 7"),
    Up("M6.5 14.5l5.5-5.5 5.5 5.5"),
    Tick("M5.5 12.5l4.5 4.5 8.5-9.5"),
    Chevron("M9 5.5l6.5 6.5L9 18.5"),
    Search("M10.5 4a6.5 6.5 0 1 0 0 13a6.5 6.5 0 0 0 0-13zM15.3 15.3L20.5 20.5"),
    Clock("M12 3.5a8.5 8.5 0 1 0 0 17a8.5 8.5 0 0 0 0-17zM12 7.500v5l3.200 2"),
    Note("M9 17.5V5.500l10-2v12M9 17.500a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0zM19 15.500a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0z"),
    Next("M4 7h11M4 12h7M4 17h7M15 12.500v7l5.500-3.500z"),
    Last("M4 7h16M4 12h16M4 17h8M17 15v6M14 18h6");

    val path: Path by lazy(LazyThreadSafetyMode.NONE) { PathParser().parsePathString(lines).toPath() }
}

@Composable
fun Line(icon: Icon, color: Color, size: Dp, modifier: Modifier = Modifier, full: Boolean = false, weight: Float = 1.8f) {
    Canvas(modifier.size(size)) {
        scale(this.size.width / 24, Offset.Zero) {
            if (full) drawPath(icon.path, color, style = Fill)
            drawPath(icon.path, color, style = Stroke(weight, cap = StrokeCap.Round, join = StrokeJoin.Round))
        }
    }
}
