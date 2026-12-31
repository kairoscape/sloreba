"""Make the README pictures in docs/, with generated tones and a made-up wallpaper: nothing of your own is in them.

    python tools/make_screenshots.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_SCALE_FACTOR", "1.25")

import numpy as np  # noqa: E402
from pedalboard.io import AudioFile  # noqa: E402
from PySide6 import QtCore, QtGui  # noqa: E402

from src import art, desktop, frame, settings, themes  # noqa: E402
from src.widgets import load_font  # noqa: E402
from tests.fakes import Sandbox, app, pump  # noqa: E402

NAMES = ("Intro", "Night drive", "Slow motion", "Echoes", "Last call", "Afterglow", "Neon rain", "Paper moon",
         "Static", "Blue hour", "Outro")

WORDS = "".join(f"[00:{i * 4:02}]{line}\n" for i, line in enumerate((
    "The city hums below the line", "We let the evening take its time", "Slow lights, slow rain, a longer road",
    "And every window down", "Some moments need a slower song", "", "Hold it there a little more", "The way it was before")))


def tone(path: Path, seed: int, seconds: int = 40, sr: int = 22050) -> None:
    """A tone whose loudness rises and falls like a song's."""
    rng = np.random.default_rng(seed)
    t = np.arange(sr * seconds) / sr
    beats = rng.uniform(0.35, 1.0, seconds * 4)
    parts = np.repeat(rng.choice([0.35, 0.6, 1.0], 8, p=[0.25, 0.35, 0.4]), seconds // 2)
    level = np.interp(t, np.arange(beats.size) / 4, beats * parts[:beats.size])
    path.parent.mkdir(parents=True, exist_ok=True)
    with AudioFile(str(path), "w", samplerate=sr, num_channels=2) as f:
        f.write(np.stack([0.8 * level * np.sin(2 * np.pi * 110 * t)] * 2).astype(np.float32))


def wallpaper() -> QtGui.QImage:
    image = QtGui.QImage(1920, 1080, QtGui.QImage.Format.Format_RGB32)
    fade = QtGui.QLinearGradient(0, 0, 1500, 1080)
    for at, color in ((0, "#1b2a6b"), (0.35, "#7b3fa0"), (0.62, "#f2785c"), (1, "#ffc371")):
        fade.setColorAt(at, QtGui.QColor(color))
    p = QtGui.QPainter(image)
    p.fillRect(image.rect(), fade)
    p.end()
    return image


def sunset() -> QtGui.QImage:
    """A made-up cover: the sun going down behind hills."""
    image = QtGui.QImage(1200, 1200, QtGui.QImage.Format.Format_RGB32)
    sky = QtGui.QLinearGradient(0, 0, 0, 800)
    for at, color in ((0, "#2b1b5a"), (0.45, "#a8407f"), (0.8, "#ff8a5c"), (1, "#ffd08a")):
        sky.setColorAt(at, QtGui.QColor(color))
    p = QtGui.QPainter(image)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.fillRect(image.rect(), sky)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor("#ffe9b8"))
    p.drawEllipse(QtCore.QPointF(660, 560), 120, 120)
    for i, color in enumerate(("#8c3a78", "#5a2a66", "#341c4a", "#180f2a")):
        hill = QtGui.QPainterPath(QtCore.QPointF(0, 1200))
        for x in range(0, 1201, 8):
            hill.lineTo(x, 620 + i * 120 + 46 * np.sin(x / (170 - 18 * i) + i * 2.1) + 22 * np.sin(x / 61 + i * 3.7))
        hill.lineTo(1200, 1200)
        p.fillPath(hill, QtGui.QColor(color))
    p.end()
    return image


def grab_themes(w) -> None:
    """Every theme that comes with the app: the moving ones two in a row, the others three, dark and light by turns."""
    every = themes.included()
    sheet(w, [t for t in every if "scene" in t.colors], 2, "moving", lambda i: "dark")
    sheet(w, [t for t in every if "scene" not in t.colors], 3, "themes", lambda i: "light" if i % 2 else "dark")


def sheet(w, wanted, across: int, name: str, mode) -> None:
    shots = []
    for i, theme in enumerate(wanted):
        settings.set_theme_name(mode(i))
        w._apply_theme(theme)
        pump(seconds=0.15)
        for _ in range(60 if "scene" in theme.colors else 0):        # what moves spreads out, while the song waits
            w._moved = 0.0
            w._move_scene()
        shots.append((theme.name, rounded(w)))
    wide, high, gap = 560, 448, 24
    down = -(-len(shots) // across)
    sheet = QtGui.QImage(across * wide + (across - 1) * gap, down * (high + 44) + (down - 1) * gap, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    sheet.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(sheet)
    font = QtGui.QFont("Cabin")
    font.setPixelSize(22)
    font.setBold(True)
    p.setFont(font)
    p.setPen(QtGui.QColor("#7D8694"))                  # readable on GitHub's light and dark pages
    for i, (title, shot) in enumerate(shots):
        spot = QtCore.QRect((i % across) * (wide + gap), (i // across) * (high + 44 + gap), wide, high)
        p.drawImage(spot, shot.scaled(spot.size(), QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                      QtCore.Qt.TransformationMode.SmoothTransformation))
        p.drawText(spot.translated(0, high).adjusted(0, 0, 0, 44 - high), QtCore.Qt.AlignmentFlag.AlignCenter, title)
    p.end()
    sheet.save(str(ROOT / "docs" / f"{name}.png"))


def rounded(widget) -> QtGui.QImage:
    """A picture of it with the corners Windows gives it."""
    shot = widget.grab().toImage()
    shot.setDevicePixelRatio(1)
    out = QtGui.QImage(shot.size(), QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(out)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QBrush(shot))
    p.drawRoundedRect(out.rect(), 14, 14)
    p.end()
    return out


def grab(widget, name: str) -> None:
    pump(seconds=0.15)
    rounded(widget).save(str(ROOT / "docs" / f"{name}.png"))


def main() -> None:
    app().setWindowIcon(QtGui.QIcon(str(ROOT / "assets/sloreba.svg")))
    load_font()
    # Glass as on Windows, but drawn in memory: nothing appears on the screen or reads the real desktop.
    frame._native = lambda: True
    frame.GlassWindow.dress = lambda self, dark: self.update()
    frame.GlassWindow.set_up_glass = lambda self, resizable=True: setattr(self, "_follow", QtCore.QTimer(self))
    with Sandbox() as box:
        desktop.desktop._take(desktop.blurred(wallpaper()))
        # The pretend screen is smaller than the window: show it as if it stood on a normal one.
        part = desktop.desktop.part
        desktop.desktop.part = lambda window, _screen: part(window.translated(260, 0), QtCore.QRect(0, 0, 1536, 864))
        settings.put("updates/check", "off")                # no question about new versions in the pictures
        album = box.dir / "Late Night Drive"
        for i, name in enumerate(NAMES, 1):
            tone(album / f"{i:02d} {name}.wav", i)
        settings.set_theme_name("dark")
        w = box.window(album / "07 Neon rain.wav")
        w.resize(1000, 800)
        pump(lambda: w.player.is_playing and w._target is None)
        w._show_art(art.Art(sunset()))
        for i in (1, 6, 9):
            w._toggle_favourite(w._queue[i])
        w._apply_preset("Slowed + Reverb")
        pump(lambda: w.player.fraction > 0.3, 10)
        w.where_label.setText("Saves to Music/Sloreba")     # not the maker's own folder names
        grab(w, "dark")
        w.mini.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.mini.show()
        w._tick()
        grab(w.mini, "mini")
        w.mini.hide()
        w._give_lyrics(WORDS, "")
        pump(seconds=0.5)
        grab(w, "lyrics")
        w._read(False)
        w._show_art(None)
        pump(seconds=0.5)
        w._toggle_theme()
        grab(w, "light")
        grab_themes(w)


if __name__ == "__main__":
    main()
