"""What there is to see of a song, behind the whole player.

Its cover fills the window with the ring as a lens on it: bright inside, darker around it, and gone behind the
buttons and sliders. A song without one gets a picture from a folder of your own if you chose one, or else a
snail, with its shell in the ring. Never so bright (in light mode: so dark) that words on it are hard to read.

Drawn once for a song and a size, then only copied: it costs next to nothing while a song plays.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui

from . import cover
from .app import ROOT
from .themes import _bright, _rgb

AROUND = 0.5                             # how bright the picture is outside the ring
OUTSIDE, DIM = 0.45, 0.16                # the snail outside the ring, and behind the words of a song
SHELL, SHELL_X, SHELL_Y, SIDE = 250, 487, 500, 1024     # in the snail's picture: its shell, and how wide it all is
KINDS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff", ".jfif"}
MOST = 3000                              # pictures; more only takes longer to look through
ANOTHER_S = 60                           # seconds until the next picture, if they change by themselves


class Art:
    """A picture. own: the song's cover; otherwise from your folder, the turn-th one for this song."""

    def __init__(self, image: QtGui.QImage, own: bool = True, turn: int = 0) -> None:
        self.image, self.own, self.turn = image, own, turn
        small = image.scaled(24, 24, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                             QtCore.Qt.TransformationMode.SmoothTransformation)
        levels = sorted(_bright((c.redF(), c.greenF(), c.blueF()))
                        for c in (small.pixelColor(x, y) for y in range(24) for x in range(24)))
        n = len(levels)
        self.brightest, self.darkest, self.middle = levels[n * 92 // 100], levels[n * 8 // 100], levels[n // 2]
        self._scaled: tuple | None = None

    def scaled(self, w: int, h: int) -> QtGui.QImage:
        """Filling this many pixels."""
        if self._scaled is None or self._scaled[0] != (w, h):
            self._scaled = ((w, h), self.image.scaled(w, h, QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                      QtCore.Qt.TransformationMode.SmoothTransformation))
        return self._scaled[1]


def share(words: float, background: float, picture: float, contrast: float) -> float:
    """How much of a picture may be seen behind words, from 0 to 1, so that they can still be read: words this
    bright (0 to 1), on a background this bright, with a picture whose parts are up to (or down to) this bright."""
    def seen(v: float) -> float:                             # colours are mixed as the eye sees them
        return min(max(v, 0.0), 1.0) ** (1 / 2.2)
    dark = words > background
    limit = seen((words + 0.05) / contrast - 0.05 if dark else (words + 0.05) * contrast - 0.05)
    start, end = seen(background), seen(picture)
    if (end <= limit) if dark else (end >= limit):           # reads well on the picture itself
        return 1.0
    return 0.0 if start == end else min(max((limit - start) / (end - start), 0.0), 1.0)


def paint(size: QtCore.QSize, dpr: float, at: QtCore.QPointF, radius: float, left: int, art: Art | None,
          colors: dict, reading: bool, bar: int) -> QtGui.QPixmap:
    """All that lies between the window and what is on it. at, radius: the ring. left: the width of the song list.
    reading: the words of the song are shown."""
    out = QtGui.QPixmap(size * dpr)
    out.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(dpr, dpr)
    if art is None:
        _snail(p, size, at, radius, colors, reading)
    else:
        _picture(p, size, dpr, at, radius, left, art, colors, reading, bar)
    p.end()
    return out


def _picture(p: QtGui.QPainter, size: QtCore.QSize, dpr: float, at: QtCore.QPointF, radius: float, left: int, art: Art,
             c: dict, reading: bool, bar: int) -> None:
    w, h, stage = size.width(), size.height(), size.width() - left
    words = _bright(_rgb(c["muted"]))
    picture = art.darkest if c["light"] else art.brightest
    behind_icons, behind_words = (share(words, c["most"], picture, k) for k in (3.0, 4.5))
    whole = 1.0 if c["light"] else 1 - 0.28 * min(max((art.middle - 0.25) / 0.5, 0.0), 1.0)      # white would dazzle
    around = whole * AROUND
    icons, low = min(around, behind_icons), min(around, behind_words * 0.55)

    # A cover is square and its middle is in the ring. One from the folder fills the window.
    if art.own:
        side = max(stage, 2 * at.y())
        spot = QtCore.QRectF(at.x() - side / 2, at.y() - side / 2, side, side)
    else:
        spot = QtCore.QRectF(left, 0, stage, h)
    image = art.scaled(round(spot.width() * dpr), round(spot.height() * dpr))
    drawn = QtCore.QRectF(0, 0, image.width() / dpr, image.height() / dpr)
    drawn.moveCenter(spot.center())

    def draw() -> None:
        p.drawImage(drawn, image)
        if left and drawn.left() > 0:                        # it goes on behind the songs, mirrored
            p.save()
            p.translate(2 * drawn.left(), 0)
            p.scale(-1, 1)
            p.drawImage(drawn, image)
            p.restore()

    draw()
    p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_DestinationIn)
    fade = QtGui.QLinearGradient(0, 0, 0, h)
    end = min(h, drawn.bottom())
    stops = ([(0, low), (h, low)] if reading else
             [(0, icons), (bar * 0.8, icons), (min(bar * 1.9, at.y()), around), (at.y() + radius * 0.55, around),
              (at.y() + radius * 1.1, low), (max(end, at.y() + radius * 1.2), 0.0 if art.own else low)])
    if reading and art.own:
        stops = [(0, low), (max(end - 160, 0), low), (end, 0.0)]
    for y, strength in stops:
        fade.setColorAt(min(max(y / h, 0.0), 1.0), QtGui.QColor.fromRgbF(0, 0, 0, strength))
    p.fillRect(QtCore.QRectF(0, 0, w, h), fade)
    if left:
        p.fillRect(QtCore.QRectF(0, 0, left, h), QtGui.QColor.fromRgbF(0, 0, 0, min(1.0, low / max(around, 0.01))))
    p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceOver)
    if reading:
        return
    p.save()
    window = QtGui.QPainterPath()
    window.addEllipse(at, radius, radius)
    brush = QtGui.QBrush(image)
    brush.setTransform(QtGui.QTransform(1 / dpr, 0, 0, 1 / dpr, drawn.x(), drawn.y()))
    p.setOpacity(whole)
    p.fillPath(window, brush)
    p.restore()
    rim = QtGui.QColor(c["text"])
    rim.setAlphaF(0.3)
    p.setPen(QtGui.QPen(rim, 1))
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    p.drawEllipse(at, radius, radius)


_snails: dict[tuple, QtGui.QImage] = {}


def snail(color: str, side: int) -> QtGui.QImage:
    """The snail in one colour, this many pixels wide."""
    key = (color, side)
    if key not in _snails:
        if len(_snails) > 3:
            _snails.clear()
        image = QtGui.QImage(str(ROOT / "assets" / "art" / "snail.webp")).scaledToWidth(
            max(1, side), QtCore.Qt.TransformationMode.SmoothTransformation)
        image = image.convertToFormat(QtGui.QImage.Format.Format_ARGB32_Premultiplied)
        p = QtGui.QPainter(image)
        p.setCompositionMode(QtGui.QPainter.CompositionMode.CompositionMode_SourceIn)
        p.fillRect(image.rect(), QtGui.QColor(color))
        p.end()
        _snails[key] = image
    return _snails[key]


def _snail(p: QtGui.QPainter, size: QtCore.QSize, at: QtCore.QPointF, radius: float, c: dict, reading: bool) -> None:
    scale = radius * 0.82 / SHELL
    image = snail(c["text"], round(SIDE * scale * p.device().devicePixelRatioF() * p.transform().m11()))
    spot = QtCore.QRectF(at.x() - SHELL_X * scale, at.y() - SHELL_Y * scale, SIDE * scale, SIDE * scale)
    window = QtGui.QPainterPath()
    window.addEllipse(at, radius, radius)
    rest = QtGui.QPainterPath()
    rest.addRect(QtCore.QRectF(QtCore.QPointF(0, 0), QtCore.QSizeF(size)))
    for path, strength in ((rest - window, OUTSIDE), (window, 1.0)):
        p.setClipPath(path)
        p.setOpacity(DIM if reading else strength)
        p.drawImage(spot, image)


# --- your own pictures ---------------------------------------------------------------------
def pictures(folder: str) -> list[str]:
    """Every picture in a folder and the folders in it. For a background thread."""
    found: list[str] = []
    for top, folders, files in os.walk(folder):
        folders[:] = sorted(f for f in folders if not f.startswith("."))
        found += [os.path.join(top, f) for f in sorted(files)
                  if os.path.splitext(f)[1].lower() in KINDS and not f.startswith(".")]
        if len(found) >= MOST:
            return found[:MOST]
    return found


def picture_for(song: str, turn: int, names: list[str]) -> int:
    """Which picture a song gets: always the same one, and after it (turn 1, 2, ...) all the others before one
    comes again. By chance, but nothing has to be remembered, and new pictures in the folder change few songs."""
    if not names:
        return -1

    def chance(i: int) -> bytes:
        return hashlib.blake2b(f"{song}\n{names[i]}".encode("utf-8", "surrogatepass"), digest_size=8).digest()
    if turn == 0:
        return max(range(len(names)), key=chance)
    return sorted(range(len(names)), key=chance, reverse=True)[turn % len(names)]


def from_folder(folder: str, song: str, turn: int) -> Art | None:
    """For a background thread."""
    names = pictures(folder)
    for t in range(turn, turn + min(len(names), 5)):         # some may be broken or gone
        try:
            image = cover.decode(Path(names[picture_for(Path(song).name, t, names)]).read_bytes())
        except OSError:
            continue
        if image is not None:
            return Art(image, own=False, turn=t)
    return None
