"""Moving backgrounds: readable, calm when they should be, and never moving behind text."""

from __future__ import annotations

import json
import time
import unittest
from unittest import mock

import numpy as np
from PySide6 import QtCore, QtGui

from src import main_window, scenes, themes
from src.settings_window import Swatch
from src.themes import Theme, contrast, find, included, parse
from src.widgets import C

from .fakes import Sandbox, app, pump, song
from .test_themes import over, rgb


class PictureTest(unittest.TestCase):
    @staticmethod
    def colors(scene) -> str:
        name, colors = parse(json.dumps({"name": "x", "accent": "#38BDF8", "scene": scene}))
        return Theme("x", name, colors).palette(True)["scene"]

    def test_each_has_a_theme_and_others_have_none(self):
        moving = [t.palette(False)["scene"] for t in included() if t.palette(False)["scene"]]
        self.assertEqual(sorted(moving), sorted(scenes.SCENES))
        self.assertEqual(find("ice").palette(False)["scene"], "")
        self.assertEqual(self.colors("rain"), "rain")
        for odd in ("lava", "", 3, None, ["rain"], {"a": 1}):         # from a later version, or a mistake
            self.assertEqual(self.colors(odd), "")

    def test_text_is_easy_to_read_on_all_of_it(self):
        """On the window itself and on a card, at every spot of the picture but the smallest dots."""
        app()
        for theme in included():
            for light in (False, True):
                c = theme.palette(light)
                if not c["scene"]:
                    continue
                image = scenes.still(c["scene"], QtCore.QSize(1000, 700), 1.0, c)
                image = image.scaled(125, 88, QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                                     QtCore.Qt.TransformationMode.SmoothTransformation)
                a = np.frombuffer(image.constBits(), np.uint8).reshape(88, 125, 4)[..., 2::-1].reshape(-1, 3) / 255
                bright = a @ [0.2126, 0.7152, 0.0722]
                worst = tuple(a[(np.argmin if light else np.argmax)(bright)])
                for key, on, least in (("muted", worst, 3.0), ("text", worst, 7.0),
                                       ("muted", over(c["side"], worst), 4.5), ("muted", over(c["panel"], worst), 4.5)):
                    self.assertGreaterEqual(contrast(rgb(c[key]), on), least, f"{theme.name} light={light} {key}")

    def test_the_previews_differ(self):
        app()
        C.update(find(themes.DEFAULT).palette(False))
        seen = set()
        for name in scenes.SCENES:
            swatch = Swatch(find(name), False)
            seen.add(bytes(swatch.grab().toImage().copy(10, 10, 90, 40).constBits()))
        self.assertEqual(len(seen), len(scenes.SCENES))


class MovingTest(unittest.TestCase):
    def setUp(self) -> None:
        sandbox = Sandbox()
        self.dir = sandbox.__enter__().dir
        self.addCleanup(sandbox.__exit__)
        self.addCleanup(lambda: C.update(find(themes.DEFAULT).palette(False)))
        song(self.dir / "A" / "1.wav", 60)
        calm = mock.patch.object(scenes, "calm", lambda: self.saving)
        calm.start()
        self.addCleanup(calm.stop)
        self.saving = False
        self.w = sandbox.window(self.dir / "A")
        pump(lambda: self.w._audio is not None and self.w._target is None)
        self.w.resize(1100, 820)

    def wear(self, name: str) -> None:
        self.w.theme = find(name)
        self.w._apply_theme()
        pump(seconds=0.05)

    def test_it_moves_only_with_such_a_theme(self):
        self.assertFalse(self.w._film.isActive())
        for name in scenes.SCENES:
            self.wear(name)
            self.assertTrue(self.w._film.isActive(), name)
            self.assertTrue(pump(lambda n=name: self.w._scene is not None and self.w._scene.name == n, 5), name)
            before = [t.look() for t in self.w._scene._things]
            self.assertTrue(pump(lambda b=before: [t.look() for t in self.w._scene._things] != b, 3), name)
        self.wear("ice")
        self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))
        self.assertIsNone(self.w._scene)

    def test_it_stops_when_nobody_can_see_it(self):
        self.wear("snow")
        self.w.hide()
        self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))
        self.w.show()
        self.assertTrue(self.w._film.isActive())
        self.w.showMinimized()
        self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))
        self.w.showNormal()
        self.assertTrue(pump(lambda: self.w._film.isActive(), 3))
        self.w.shut_down()
        self.assertFalse(self.w._film.isActive())

    def test_it_rests_without_music(self):
        with mock.patch.object(main_window, "SETTLE", 0.3):
            self.w.player.pause()
            self.wear("snow")
            self.assertTrue(pump(lambda: self.w._scene is not None, 3), "the snow is there")
            self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))
            self.assertIsNotNone(self.w._scene)
            self.w.resize(1000, 800)
            self.assertTrue(self.w._film.isActive(), "for the new size")
            self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))
            self.w._toggle_play()
            self.assertTrue(self.w._film.isActive())
            pump(seconds=0.6)
            self.assertTrue(self.w._film.isActive())
            self.w._toggle_play()
            self.assertTrue(pump(lambda: not self.w._film.isActive(), 3))

    def test_it_stands_still_while_the_computer_saves_energy(self):
        self.saving = True
        self.wear("snow")
        self.w._calm_looked = 0.0
        self.w._move_scene()
        self.assertIsNone(self.w._scene)
        self.assertTrue(self.w._film.isActive(), "it looks again later")
        self.assertGreaterEqual(self.w._film.interval(), 1000, "but not all the time")

    def test_nothing_moves_behind_the_cards(self):
        """Only the open part is painted again, and most of it isn't either."""
        self.wear("rain")
        self.w._film.stop()
        cards = self.w.cards()
        self.assertEqual(len(cards), 5)
        scene = scenes.Scene("rain", C)
        whole = self.w.width() * self.w.height()
        for _ in range(40):
            region = scene.move(0.042, self.w.width(), self.w.height(), cards)
            for card in cards:
                self.assertFalse(region.intersects(card))
            self.assertLess(sum(r.width() * r.height() for r in region), whole * 0.06)

    def test_things_stay_in_number_and_in_reach(self):
        for name in scenes.SCENES:
            scene = scenes.Scene(name, find(name).palette(False))
            for size in ((400, 300), (2500, 1400), (900, 600)):
                for _ in range(200):
                    scene.move(0.2, *size, [])
                self.assertEqual(len(scene._things), len(scene._looks))
                self.assertLess(len(scene._things), 340)
                image = QtGui.QImage(*size, QtGui.QImage.Format.Format_RGB32)
                image.fill(0)
                p = QtGui.QPainter(image)
                for _ in range(30):                              # a firefly is dark half of the time
                    scene.move(0.2, *size, [])
                    scene.paint(p, QtGui.QRegion(image.rect()), 1.0)
                p.end()
                self.assertGreater(int(np.frombuffer(image.constBits(), np.uint8).reshape(-1, 4)[:, :3].max()), 40, name)

    def test_the_small_player_stands_still(self):
        self.wear("rain")
        self.w.mini.grab()
        self.assertIsNone(self.w.mini._scene)

    def test_a_long_break_does_not_make_it_jump(self):
        self.wear("rain")
        pump(lambda: self.w._scene is not None)
        with mock.patch.object(self.w._scene, "move", return_value=QtGui.QRegion()) as move:
            self.w._moved = time.monotonic() - 60
            self.w._move_scene()
        self.assertLessEqual(move.call_args.args[0], 0.2)


if __name__ == "__main__":
    unittest.main()
