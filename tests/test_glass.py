"""The glass: the blurred desktop picture, how readable text stays on it, and which part of it shows."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from PySide6 import QtCore, QtGui

from src import desktop

from .fakes import Sandbox, app, pump


def plain(color: str, width=320, height=180) -> QtGui.QImage:
    image = QtGui.QImage(width, height, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    return image


class GlassTest(unittest.TestCase):
    def setUp(self) -> None:
        app()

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
