"""Make the README pictures in docs/, with generated tones instead of real songs.

    python tools/make_screenshots.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "xcb")

import numpy as np  # noqa: E402
from pedalboard.io import AudioFile  # noqa: E402
from PySide6 import QtCore, QtGui  # noqa: E402

from src import settings  # noqa: E402
from tests.fakes import Sandbox, app, pump  # noqa: E402

NAMES = ("Intro", "Night drive", "Slow motion", "Echoes", "Last call", "Afterglow", "Neon rain", "Paper moon",
         "Static", "Blue hour", "Outro")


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


def grab(widget, name: str) -> None:
    pump(seconds=0.15)
    widget.grab().save(str(ROOT / "docs" / f"{name}.png"))


def main() -> None:
    app().setWindowIcon(QtGui.QIcon(str(ROOT / "assets/sloreba.svg")))
    with Sandbox() as box:
        album = box.dir / "Late Night Drive"
        for i, name in enumerate(NAMES, 1):
            tone(album / f"{i:02d} {name}.wav", i)
        settings.set_theme_name("dark")
        w = box.window(album / "07 Neon rain.wav")
        w.resize(1000, 800)
        pump(lambda: w.player.is_playing and w._target is None)
        w._apply_preset("Slowed + Reverb")
        pump(lambda: w.player.fraction > 0.3, 10)
        w.where_label.setText("Saves to Music/Sloreba")     # not the maker's own folder names
        grab(w, "dark")
        w.mini.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.mini.show()
        w._tick()
        grab(w.mini, "mini")
        w.mini.hide()
        w._toggle_theme()
        grab(w, "light")


if __name__ == "__main__":
    main()
