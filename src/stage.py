"""What fills the middle of the player: the ring around the song, and the song's words in its place."""

from __future__ import annotations

import math

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .art import SHELL_X, SHELL_Y, SIDE, snail
from .lyrics import Lyrics
from .widgets import C

SOLID = QtCore.Qt.PenStyle.SolidLine
QUICK = 220                              # milliseconds; nothing in the app moves for longer than this


class Ring(QtWidgets.QWidget):
    """The song from 12 o'clock around, each bar as loud as its part of the song. Drag along it to jump. What is
    seen through it is painted by the window."""

    seek = QtCore.Signal(float)
    moved = QtCore.Signal()              # it lies somewhere else now
    BARS, BAND = 120, 34

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(236, 236)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName("Song position")
        self._levels: np.ndarray | None = None
        self._bands: list[tuple[float, float, str]] = []
        self._fraction = 0.0
        self._held: float | None = None

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        return self.minimumSize()                            # and all the room there is

    # --- where things are --------------------------------------------------------------------
    @property
    def center(self) -> QtCore.QPointF:
        return QtCore.QPointF(self.width() / 2, self.height() / 2)

    @property
    def outer(self) -> float:
        return min(self.width(), self.height(), 560) / 2 - 2

    @property
    def lens(self) -> float:
        """The radius of the window in it."""
        return self.outer - self.BAND

    def steps(self) -> int:
        """How many of the screen's own pixels its knob goes around by."""
        return max(1, round(2 * math.pi * (self.outer - self.BAND + 7) * self.devicePixelRatioF()))

    def _spot(self, fraction: float, radius: float) -> QtCore.QPointF:
        a = 2 * math.pi * fraction
        return self.center + QtCore.QPointF(math.sin(a), -math.cos(a)) * radius

    # --- what it shows -----------------------------------------------------------------------
    def set_peaks(self, peaks: np.ndarray) -> None:
        self._levels = None
        if len(peaks):
            edges = np.linspace(0, len(peaks), min(self.BARS, len(peaks)) + 1).astype(int)
            self._levels = np.maximum.reduceat(peaks, edges[:-1])
        self.update()

    def set_bands(self, bands: list[tuple[float, float, str]]) -> None:
        """Effects on parts of the song: (start, end) as fractions, colour."""
        if bands != self._bands:
            self._bands = bands
            self.update()

    def set_fraction(self, f: float) -> None:
        if self._held is not None:
            return
        old, n = self._fraction, self.steps()
        if round(old * n) == round(f * n):
            return
        self._fraction = f
        if abs(f - old) > 0.02:
            self.update()
            return
        middle = self.outer - self.BAND / 2                         # only where the knob went
        a, b = self._spot(old, middle), self._spot(f, middle)
        m = self.BAND / 2 + 9
        self.update(QtCore.QRectF(a, b).normalized().adjusted(-m, -m, m, m).toAlignedRect())

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        area = QtCore.QRectF(event.rect()).adjusted(-4, -4, 4, 4)
        inner, most = self.outer - self.BAND + 8, self.BAND - 9
        for start, end, color in self._bands:
            tint = QtGui.QColor(color)
            tint.setAlpha(120)
            r = inner + most / 2
            p.setPen(QtGui.QPen(tint, most + 4, SOLID, QtCore.Qt.PenCapStyle.FlatCap))
            p.drawArc(QtCore.QRectF(self.center.x() - r, self.center.y() - r, 2 * r, 2 * r),
                      round((90 - 360 * start) * 16), round(-360 * 16 * (end - start)))
        ahead, near, far = QtGui.QColor(C["text"]), QtGui.QColor(C["accent"]), QtGui.QColor(C["accent_far"])
        ahead.setAlphaF(0.42)
        n = self.BARS if self._levels is None else len(self._levels)
        width = min(3.0, 2 * math.pi * inner / n * 0.42)
        bars = range(n)
        if max(area.width(), area.height()) < self.outer / 2:         # the knob has moved: only the few bars there
            some = round(self._at(area.center()) * n)
            bars = {(some + i) % n for i in range(-1 - n // 12, 2 + n // 12)}
        for i in bars:
            v = 0.1 if self._levels is None else max(0.1, float(self._levels[i]))
            a, b = self._spot(i / n, inner), self._spot(i / n, inner + max(3.0, most * v ** 1.25))
            if not QtCore.QRectF(a, b).normalized().adjusted(-3, -3, 3, 3).intersects(area):
                continue
            if i < self._fraction * n:
                k = i / n
                color = QtGui.QColor.fromRgbF(*(x + (y - x) * k for x, y in zip(far.getRgbF()[:3], near.getRgbF()[:3])))
            else:
                color = ahead
            p.setPen(QtGui.QPen(color, width, SOLID, QtCore.Qt.PenCapStyle.RoundCap))
            p.drawLine(a, b)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(C["text"]))
        p.drawEllipse(self._spot(self._fraction, inner - 1), 5, 5)

    def moveEvent(self, event) -> None:  # noqa: N802
        self.moved.emit()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self.moved.emit()

    # --- jumping -----------------------------------------------------------------------------
    def _on_it(self, pos: QtCore.QPointF) -> bool:
        d = pos - self.center
        return self.lens - 10 <= math.hypot(d.x(), d.y()) <= self.outer + 10

    def _at(self, pos: QtCore.QPointF) -> float:
        d = pos - self.center
        return math.atan2(d.x(), -d.y()) / (2 * math.pi) % 1.0

    def _go(self, f: float) -> None:
        self._held = self._fraction = f
        self.update()
        self.seek.emit(f)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if self._levels is not None and e.button() == QtCore.Qt.MouseButton.LeftButton and self._on_it(e.position()):
            self._go(self._at(e.position()))
        else:
            e.ignore()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._held is None:
            self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor if self._levels is not None
                           and self._on_it(e.position()) else QtCore.Qt.CursorShape.ArrowCursor)
            return
        f = self._at(e.position())                          # not over the top into the other end
        self._go(0.0 if f - self._held > 0.5 else 0.9999 if self._held - f > 0.5 else f)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._held = None


class SnailPicture(QtWidgets.QWidget):
    """The snail on the first screen."""

    def __init__(self, height: int = 190) -> None:
        super().__init__()
        self._k = height / 640                              # it doesn't fill its square picture
        self.setFixedSize(round(900 * self._k), height)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
        side = SIDE * self._k
        at = QtCore.QPointF(self.width() / 2 - SHELL_X * self._k, self.height() * 0.45 - SHELL_Y * self._k)
        p.drawImage(QtCore.QRectF(at, QtCore.QSizeF(side, side)), snail(C["text"], round(side * self.devicePixelRatioF())))


class LyricsView(QtWidgets.QWidget):
    """The words of the song. Those with times follow it, and a click on a line goes there."""

    seek = QtCore.Signal(float)          # seconds
    WIDE, SPACE, ALONE = 620, 20, 3500   # ALONE: milliseconds until they follow the song again after scrolling

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(200)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self.setAccessibleName("Lyrics")
        self.lyrics: Lyrics | None = None
        self.line = -1
        self._scroll = 0.0
        self._places: list[tuple[float, float]] = []         # top and height of every line
        self._laid: tuple | None = None
        self._over = -1
        self._glide = QtCore.QVariantAnimation(self, duration=QUICK)
        self._glide.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        self._glide.valueChanged.connect(self._to)
        self._free = QtCore.QTimer(self, singleShot=True, interval=self.ALONE)
        self._free.timeout.connect(self._follow)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        return self.minimumSize()

    def set_lyrics(self, lyrics: Lyrics | None) -> None:
        self.lyrics, self.line, self._laid, self._over = lyrics, -1, None, -1
        self._free.stop()
        self._glide.stop()
        self._scroll = 0.0
        self.update()

    def set_seconds(self, seconds: float) -> None:
        if self.lyrics is None or not self.lyrics.timed:
            return
        line = self.lyrics.at(seconds + 0.15)
        if line != self.line:
            self.line = line
            self.update()
            if not self._free.isActive():
                self._follow()

    # --- layout ------------------------------------------------------------------------------
    def _font(self) -> QtGui.QFont:
        font = QtGui.QFont(self.font())
        font.setPixelSize(26 if self.lyrics is not None and self.lyrics.timed else 20)
        font.setWeight(QtGui.QFont.Weight.Bold)
        return font

    FLAGS = QtCore.Qt.AlignmentFlag.AlignCenter | QtCore.Qt.TextFlag.TextWordWrap

    def _wide(self) -> int:
        return min(self.WIDE, self.width() - 48)

    def _text(self, i: int) -> str:
        return self.lyrics.lines[i].text or ("♪" if self.lyrics.timed else "")

    def _lay(self) -> None:
        if self.lyrics is None or self._laid == (self.lyrics, self.width()):
            return
        self._laid = (self.lyrics, self.width())
        fm, y, self._places = QtGui.QFontMetrics(self._font()), 0.0, []
        space = self.SPACE if self.lyrics.timed else 8
        for i in range(len(self.lyrics.lines)):
            box = fm.boundingRect(QtCore.QRect(0, 0, self._wide(), 10_000), int(self.FLAGS), self._text(i) or " ")
            self._places.append((y, max(box.height(), fm.height()) + space))
            y += self._places[-1][1]
        self._scroll = self._wanted() if not self._free.isActive() else self._fit(self._scroll)

    def _limits(self) -> tuple[float, float]:
        """How far up and down it goes, as the place in the text that is in the middle."""
        if not self._places:
            return 0.0, 0.0
        end = sum(self._places[-1])
        if self.lyrics.timed:
            return self._places[0][1] / 2, end - self._places[-1][1] / 2
        half = self.height() / 2 - 48
        return (end / 2, end / 2) if end <= 2 * half else (half, end - half)

    def _fit(self, y: float) -> float:
        low, high = self._limits()
        return min(max(y, low), high)

    def _wanted(self) -> float:
        if not self._places or not self.lyrics.timed:
            return self._limits()[0]
        top, high = self._places[max(self.line, 0)]
        return top + high / 2

    def _to(self, y: float) -> None:
        self._scroll = y
        self.update()

    def _follow(self) -> None:
        self._lay()
        if self.lyrics is None or not self.lyrics.timed:
            return
        self._glide.stop()
        if not self.isVisible():
            self._scroll = self._wanted()
            return
        self._glide.setStartValue(float(self._scroll))
        self._glide.setEndValue(float(self._wanted()))
        self._glide.start()

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._laid = None

    # --- drawing -----------------------------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        if self.lyrics is None:
            return
        self._lay()
        p = QtGui.QPainter(self)
        p.setFont(self._font())
        p.setPen(QtGui.QColor(C["text"]))
        h, wide = self.height(), self._wide()
        for i, (top, high) in enumerate(self._places):
            y = top - self._scroll + h / 2
            if y + high < 0 or y > h:
                continue
            edge = min(1.0, max(0.0, min(y + high / 2, h - y - high / 2) / (h * 0.16)))      # gone at both ends
            strong = 1.0 if not self.lyrics.timed or i == self.line else 0.8 if i == self._over else 0.5
            p.setOpacity(edge * strong)
            p.drawText(QtCore.QRectF((self.width() - wide) / 2, y, wide, high), int(self.FLAGS), self._text(i))

    # --- by hand -----------------------------------------------------------------------------
    def _line_at(self, pos: QtCore.QPointF) -> int:
        if self.lyrics is None or not self.lyrics.timed or abs(pos.x() - self.width() / 2) > self._wide() / 2:
            return -1
        y = pos.y() - self.height() / 2 + self._scroll
        return next((i for i, (top, high) in enumerate(self._places) if top <= y < top + high), -1)

    def wheelEvent(self, e) -> None:  # noqa: N802
        self._glide.stop()
        self._free.start()
        self._to(self._fit(self._scroll - (e.pixelDelta().y() or e.angleDelta().y() / 120 * 60)))
        e.accept()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        over = self._line_at(e.position())
        if over != self._over:
            self._over = over
            self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor if over >= 0 else QtCore.Qt.CursorShape.ArrowCursor)
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._over = -1
        self.update()

    def mousePressEvent(self, e) -> None:  # noqa: N802
        line = self._line_at(e.position())
        if line >= 0 and e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.line = line
            self._free.stop()
            self._follow()
            self.seek.emit(self.lyrics.lines[line].at)
        else:
            e.ignore()
