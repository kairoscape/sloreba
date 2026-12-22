"""The glass: the blurred desktop picture, how readable text stays on it, and which part of it shows."""

from __future__ import annotations

import os
import unittest
from unittest import mock

import numpy as np
from PySide6 import QtCore, QtGui

from src import desktop
from src.look import LOOKS

from .fakes import Sandbox, app, pump


def plain(color: str, width=320, height=180) -> QtGui.QImage:
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    return image


def brightness(rgb) -> float:
    c = np.asarray(rgb, float)
    c = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return float(c @ (0.2126, 0.7152, 0.0722))


def contrast(a, b) -> float:
    a, b = sorted((brightness(a), brightness(b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


def over(top: str, below: np.ndarray, alpha: float | None = None) -> np.ndarray:
    c = QtGui.QColor(top)
    alpha = c.alphaF() if alpha is None else alpha
    return below * (1 - alpha) + np.array(c.getRgbF()[:3]) * alpha


class GlassTest(unittest.TestCase):
    def setUp(self) -> None:
        app()

    def test_text_is_readable_over_any_desktop(self):
        for look, themes in LOOKS.items():
            for theme, c in themes.items():
                for color in ("#ffffff", "#000000", "#ffe000", "#ff0000", "#0000ff", "#00ff00"):
                    image = desktop.behind_glass(desktop.blurred(plain(color)), theme == "light")
                    below = np.array(image.pixelColor(image.width() // 2, image.height() // 2).getRgbF()[:3])
                    for canvas in ("canvas_top", "canvas_low"):
                        window = over(c[canvas], below, c["tint"])
                        for key, surface, least in (("muted", window, 3.0), ("text", over(c["side"], window), 7.0),
                                                    ("muted", over(c["side"], window), 4.5),
                                                    ("muted", over(c["panel"], window), 4.5),
                                                    ("accent", over(c["panel"], window), 4.5),
                                                    ("muted", over(c["hero_top"], window), 4.5)):
                            with self.subTest(look=look, theme=theme, desktop=color, text=key):
                                self.assertGreaterEqual(contrast(QtGui.QColor(c[key]).getRgbF()[:3], surface), least)

    def test_shows_the_part_behind_the_window(self):
        screen = QtCore.QRect(1920, 0, 1920, 1080)                       # a second screen
        part = desktop.Desktop.part(QtCore.QRectF(1920, 0, 960, 1080), screen)
        self.assertEqual(part, QtCore.QRectF(desktop.WIDTH // 2, desktop.HEIGHT // 2, desktop.WIDTH / 2, desktop.HEIGHT))

    def test_a_window_over_the_side_still_has_a_picture(self):
        image = desktop.behind_glass(desktop.blurred(plain("#336699")), False)
        screen = QtCore.QRect(0, 0, 1920, 1080)
        for x, y in ((-900, 0), (1880, 500), (300, 1000)):
            part = desktop.Desktop.part(QtCore.QRectF(x, y, 960, 540), screen)
            self.assertTrue(QtCore.QRectF(image.rect()).contains(part), (x, y))

    def test_follows_a_new_wallpaper_and_a_plain_desktop(self):
        with Sandbox() as box:
            path = box.dir / "wall.png"
            plain("#ff0000").save(str(path))
            d = desktop.Desktop()
            with mock.patch.object(desktop, "_wallpaper", lambda: str(path)):
                d.look()
                self.assertTrue(pump(lambda: d.image(False) is not None))
                red = d.image(False).pixelColor(100, 100)
                self.assertGreater(red.red(), red.blue() + 50)
                plain("#0000ff").save(str(path))
                os.utime(path, (1, 1))                                   # another picture, same name
                d.look()
                self.assertTrue(pump(lambda: d.image(False).pixelColor(100, 100).blue() > 50))
            with mock.patch.object(desktop, "_wallpaper", lambda: ""):   # or transparency switched off
                d.look()
                self.assertIsNone(d.image(False))

    def test_a_broken_wallpaper_gives_a_solid_window(self):
        with Sandbox() as box:
            path = box.dir / "wall.jpg"
            path.write_bytes(b"not a picture")
            d, seen = desktop.Desktop(), []
            d.changed.connect(lambda: seen.append(1))
            with mock.patch.object(desktop, "_wallpaper", lambda: str(path)):
                d.look()
                self.assertTrue(pump(lambda: bool(seen)))
            self.assertIsNone(d.image(False))


if __name__ == "__main__":
    unittest.main()
