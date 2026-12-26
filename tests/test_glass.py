"""The glass: the blurred desktop picture, how readable text stays on it, and which part of it shows."""

from __future__ import annotations

import os
import unittest
from unittest import mock

from PySide6 import QtCore, QtGui, QtWidgets

from src import desktop, frame, main_window, mini
from src.widgets import C

from .fakes import Sandbox, app, pump, song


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
                self.assertTrue(pump(lambda: d.image(False) is None))

    def test_round_corners_stay_clear_and_the_light_is_in_its_place(self):
        with Sandbox() as box:
            w = box.window(song(box.dir / "Album" / "a.wav", 20))
            w.resize(900, 700)
            self.assertTrue(pump(lambda: w.sidebar.isVisible()))
            pump(seconds=0.1)
            image = w.grab().toImage()
            for x in (0, image.width() - 1):
                for y in (0, image.height() - 1):
                    self.assertEqual(image.pixelColor(x, y).alpha(), 0, (x, y))
            wash = w._ground[1].toImage()
            dpr = w.devicePixelRatioF()
            for x, y in ((600, 20), (880, 350), (500, 690)):             # empty spots
                at = QtCore.QPoint(round(x * dpr), round(y * dpr))
                a, b = image.pixelColor(at), wash.pixelColor(at)
                self.assertLess(max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())), 4)

    def test_the_window_knows_its_edges_before_windows_asks(self):
        """Windows asks while the window is being made. A wrong answer made it a little smaller at every start."""
        known = []
        with Sandbox() as box, mock.patch.object(frame, "_native", lambda: True), \
                mock.patch.object(frame.GlassWindow, "dress", lambda self, dark: None), \
                mock.patch.object(main_window.MainWindow, "create", lambda self: known.append(self._resizable)), \
                mock.patch.object(mini.MiniPlayer, "create", lambda self: known.append(self._resizable)), \
                mock.patch.object(QtWidgets.QWidget, "windowHandle", lambda self: mock.MagicMock(
                    frameMargins=QtCore.QMargins)):
            main_window.MainWindow().shut_down()
        self.assertEqual(known, [True, False])

    def test_a_window_far_outside_the_screen_is_still_solid(self):
        with Sandbox() as box:
            w = box.window()
            w._set_mode("light")
            desktop.desktop._take(desktop.blurred(plain("#884422")))
            self.addCleanup(desktop.desktop._take, None)
            with mock.patch.object(frame, "_native", lambda: True), \
                    mock.patch.object(desktop.desktop, "look", lambda: None):
                w.resize(QtGui.QGuiApplication.primaryScreen().size().width() * 3, 500)
                w.grab()
                ground = w._ground[1].toImage()
                expected = QtGui.QImage(ground.size(), QtGui.QImage.Format.Format_RGB32)
                expected.fill(QtGui.QColor(C["canvas_low"]))
                p = QtGui.QPainter(expected)
                p.drawPixmap(0, 0, w._wash[1])
                p.end()
            at = QtCore.QPoint(ground.width() - 5, 250)
            for part in ("red", "green", "blue"):
                self.assertAlmostEqual(getattr(ground.pixelColor(at), part)(),
                                       getattr(expected.pixelColor(at), part)(), delta=2)

    def test_both_windows_are_solid_in_front_of_a_wallpaper(self):
        """On Linux too, where a window may not know its place. The floating player once had no background."""
        with Sandbox() as box:
            w = box.window(song(box.dir / "Album" / "a.wav", 20))
            self.assertTrue(pump(lambda: w._audio is not None))
            w.mini.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            desktop.desktop._take(desktop.blurred(plain("#884422")))
            self.addCleanup(desktop.desktop._take, None)
            for unplaced in (False, True):
                with mock.patch.object(frame, "_unplaced", lambda on=unplaced: on), \
                        mock.patch.object(desktop.desktop, "look", lambda: None):
                    w.mini.show()
                    for window in (w, w.mini):
                        window._ground = None
                        image = window.grab().toImage()
                        at = image.pixelColor(image.width() // 2, image.height() - 6)
                        self.assertEqual(at.alpha(), 255, (type(window).__name__, unplaced))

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
