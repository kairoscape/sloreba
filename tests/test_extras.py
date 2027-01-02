"""Playlists, sounds of your own, the sleep timer, the ring and searching the list."""

from __future__ import annotations

import math
import time
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtTest

from src import places, sounds
from src.dsp import Params

from .fakes import Sandbox, pump, song


class ExtrasTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)

    def open(self, n: int = 3, seconds: int = 60):
        self.songs = [song(self.box.dir / "Album" / f"{i:02} Song {i}.wav", seconds) for i in range(1, n + 1)]
        w = self.box.window(self.songs[0])
        self.assertTrue(pump(lambda: w._audio is not None))
        w.player.pause()
        return w

    # --- playlists -------------------------------------------------------------------------------
    def test_playlists_from_anywhere(self):
        top = self.box.dir
        file = top / "other.m3u"
        file.write_bytes("#EXTM3U\r\n#EXTINF:1,x\r\nA/é.mp3\r\n/b.mp3\r\nhttp://radio\r\nA/é.mp3\r\n".encode("cp1252"))
        found = places.songs_of(str(file))
        self.assertEqual([Path(p).name for p in found], ["é.mp3", "b.mp3"])
        self.assertEqual(Path(found[0]).parent, top / "A")
        self.assertIsNone(places.songs_of(str(top / "gone.m3u8")))

    def test_names_become_files(self):
        one, two = places.new_list("Late: night/", ["/a.mp3"]), places.new_list("late  night", [])
        self.assertEqual([Path(p).stem for p in (one, two)], ["Late night", "late night 2"])
        self.assertEqual(Path(places.new_list("con", [])).stem, "con list")
        self.assertEqual(Path(places.new_list("../..", [])).parent, places.lists_folder())
        self.assertEqual(places.my_lists(), sorted(places.my_lists(), key=lambda p: Path(p).stem.casefold()))
        self.assertTrue(places.is_mine(one))

    def test_making_and_playing_one(self):
        w = self.open()
        with mock.patch.object(w, "_ask_name", return_value="Evening"):
            w._new_list([self.songs[2]])
        path = places.my_lists()[0]
        w._add_to_list(path, self.songs[0])
        w._add_to_list(path, self.songs[0])
        self.assertEqual(places.songs_of(path), [self.songs[2], self.songs[0]])
        w._choose_place(path)
        self.assertTrue(pump(lambda: w._queue_folder == path and w._path == self.songs[2]))
        self.assertEqual(w.album_label.text(), "Evening")
        w._take_from_list(path, self.songs[0])
        self.assertEqual(w._queue, [self.songs[2]])
        names = [a.text() for a in w._places_menu().actions()]
        self.assertEqual(names.count("Evening"), 1, "not among the folders as well")

    def test_play_next(self):
        w = self.open(5)
        w._play_next(self.songs[3])
        self.assertEqual(w._following(), 3)
        w._index = 3
        self.assertEqual(w._following(), 1, "then it goes on where it was")

    # --- sounds ----------------------------------------------------------------------------------
    def test_a_sound_of_your_own(self):
        w = self.open(1)
        w._apply_preset("Nightcore")
        self.assertTrue(w.keep_sound_btn.isHidden(), "it has a name already")
        w._set(speed=0.77, reverb=0.2)
        self.assertEqual(w.keep_sound_btn.text(), "Save this sound")
        with mock.patch.object(w, "_ask_name", return_value="  Rainy   drive "):
            w._keep_sound()
        self.assertEqual(sounds.all()["Rainy drive"].speed, 0.77)
        self.assertTrue(w.preset_buttons["Rainy drive"].isChecked())
        self.assertIn("Rainy drive", [a.text() for a in w.sound_menu.actions()])
        w._apply_preset("Original")
        w._apply_preset("Rainy drive")
        self.assertEqual(w.params.speed, 0.77)
        w._keep_sound()                                      # the button says Delete now
        self.assertEqual(sounds.all(), {})
        self.assertNotIn("Rainy drive", w.preset_buttons)
        self.assertNotIn("Rainy drive", [a.text() for a in w.sound_menu.actions()])

    def test_sounds_survive_bad_files(self):
        self.assertEqual(sounds.tidy("original"), "original 2")
        self.assertFalse(sounds.keep(" \n ", Params()))
        sounds._file().parent.mkdir(parents=True, exist_ok=True)
        for text in ("", "[]", '{"sounds": 3}', '{"sounds": {"A": null, "B": {"speed": "x"}}}'):
            sounds._file().write_text(text)
            self.assertLessEqual(set(sounds.all()), {"A", "B"})
        self.assertTrue(sounds.keep("C", Params(speed=0.9)))
        self.assertEqual(sounds.all()["C"].speed, 0.9)

    # --- sleep timer -----------------------------------------------------------------------------
    def test_it_falls_asleep_softly(self):
        w = self.open(1, seconds=600)
        w.volume_btn.set_volume(0.8)
        loud = w.player._volume
        w._set_sleep(15)
        self.assertIn("15 min left", w._sleep_label())
        w.player.play()
        w._sleeping.setInterval(5)
        w._sleep = time.monotonic() - 1
        w._tick()
        self.assertTrue(pump(lambda: w.player._volume < loud * 0.6, 5))
        self.assertTrue(pump(lambda: not w.player.is_playing, 5))
        self.assertEqual((w._sleep, w.player._volume), (0, loud))

    def test_it_waits_while_the_music_is_paused(self):
        w = self.open(1, seconds=600)
        w._ticker.stop()
        w._set_sleep(15)
        w._tick()
        w._ticked -= 600                                     # ten minutes of silence
        w._tick()
        left = w._sleep - time.monotonic()
        self.assertAlmostEqual(left, 1500, delta=2)          # the 15 are still there, after those ten
        w._sleep -= 600
        w.player.play()
        w._ticked -= 600
        w._tick()
        self.assertAlmostEqual(w._sleep - time.monotonic(), 900, delta=2)

    def test_after_this_song(self):
        w = self.open(3, seconds=10)
        w._set_sleep("song")
        w.player.play()
        self.assertTrue(pump(lambda: not w.player.is_playing and not w._sleep, 10))
        self.assertEqual(w._path, self.songs[0])

    # --- the ring --------------------------------------------------------------------------------
    def test_the_ring_is_for_jumping_and_its_middle_is_not(self):
        w = self.open(1)
        w._ticker.stop()
        r, B = w.ring, QtCore.Qt.MouseButton

        def spot(f: float, k: float = 1.0) -> QtCore.QPoint:
            return (r.center + QtCore.QPointF(math.sin(2 * math.pi * f), -math.cos(2 * math.pi * f)) * (r.outer - 17) * k).toPoint()
        QtTest.QTest.mouseClick(r, B.LeftButton, pos=spot(0.25))
        self.assertAlmostEqual(w.player.fraction, 0.25, delta=0.01)
        QtTest.QTest.mouseClick(r, B.LeftButton, pos=spot(0.7, 0.3))
        self.assertAlmostEqual(w.player.fraction, 0.25, delta=0.01)
        QtTest.QTest.mousePress(r, B.LeftButton, pos=spot(0.95))
        QtTest.QTest.mouseMove(r, spot(0.05))
        self.assertGreater(r._fraction, 0.99, "not over the top into the beginning")
        QtTest.QTest.mouseRelease(r, B.LeftButton, pos=spot(0.05))

    # --- searching -------------------------------------------------------------------------------
    def test_searching_a_long_list(self):
        w = self.open(14, seconds=2)
        w.resize(1000, 800)
        pump(seconds=0.1)
        self.assertTrue(w.search_btn.isVisible())
        w._search()
        w.search_box.setText("song 1")
        self.assertEqual(sum(not w.tracks.item(i).isHidden() for i in range(14)), 6)
        w._escape()
        self.assertTrue(all(not w.tracks.item(i).isHidden() for i in range(14)))


if __name__ == "__main__":
    unittest.main()
