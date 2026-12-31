"""Going on where you stopped, the last folders, the favourites, and files that come and go."""

from __future__ import annotations

import json
import os
import shutil
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PySide6 import QtCore, QtTest, QtWidgets

from src import main_window, places, settings
from src.compact import Compact

from .fakes import Sandbox, pump, song


class PlacesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)

    def album(self, name="A", n=4, seconds=40.0):
        return [song(self.box.dir / name / f"{name}{i}.wav", seconds, sr=8000) for i in range(1, n + 1)]

    def folder(self, name):
        return str(self.box.dir / name)

    def ready(self, w):
        self.assertTrue(pump(lambda: w._audio is not None and w._target is None and w._going is None), "never opened")

    def open(self, path):
        w = self.box.window(path)
        self.assertTrue(pump(lambda: w.player.is_playing and w._target is None), "the song never started")
        return w

    def again(self):
        """Sloreba is started once more, without a song."""
        settings._cache.clear()
        w = self.box.window()
        w.resume()
        return w

    def stop_at(self, w, seconds):
        w.player.pause()
        w.player.seek(seconds / w.player.source_seconds)

    # --- going on where it stopped --------------------------------------------------------------
    def test_goes_on_where_it_stopped(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        w._pick_track(2)
        self.assertTrue(pump(lambda: w._path == songs[2] and w._target is None))
        self.stop_at(w, 21.5)
        w.shut_down()
        w = self.again()
        self.ready(w)
        self.assertEqual((w._path, w._index, w._queue), (songs[2], 2, songs))
        self.assertAlmostEqual(w.player.position_seconds, 21.5, delta=0.2)
        self.assertFalse(w.player.is_playing)                  # quiet until you press play
        self.assertIsNone(w._prefetched)                       # and no second song in memory for nothing
        self.assertAlmostEqual(w.ring._fraction, 21.5 / 40, delta=0.01)
        w._toggle_play()
        self.assertTrue(pump(lambda: w.player.position_seconds > 22), "doesn't go on from there")
        self.assertTrue(pump(lambda: w._prefetched is not None))

    def test_after_an_update_the_music_goes_on_by_itself(self):
        self.album()
        for state, playing, ago, goes_on in (("installing", True, 5, True), ("installing", False, 5, False),
                                             ("", True, 5, False), ("installing", True, 9999, False)):
            w = self.open(self.folder("A"))
            if not playing:
                w.player.pause()
            w.updates.state = state
            w.shut_down()
            if at := settings.get("updates/played"):
                settings.put("updates/played", str(int(at) - ago))
            for goes_on in (goes_on, False):                   # the start after that one is quiet again
                w = self.again()
                self.ready(w)
                pump(seconds=0.2)
                self.assertEqual(w.player.is_playing, goes_on, (state, playing, ago))
                w.shut_down()

    def test_a_song_on_its_own_comes_back_too(self):
        songs = self.album()
        song(self.box.dir / "A" / "inside" / "x.wav", sr=8000)
        w = self.open(songs[1])
        self.stop_at(w, 10)
        w.shut_down()
        w = self.again()
        self.ready(w)
        self.assertEqual((w._path, w._queue), (songs[1], songs))     # without the folder inside, as before

    def test_an_unusual_file_comes_back_on_its_own(self):
        os.rename(self.album(n=2)[1], odd := self.folder("A") + os.sep + "talk.xyz")
        w = self.open(odd)
        w.shut_down()
        w = self.again()
        self.ready(w)
        self.assertEqual((w._path, w._queue), (odd, [odd]))

    def test_a_power_cut_costs_little(self):
        with mock.patch.object(main_window, "KEEP_EVERY", 0.05):
            w = self.open(self.album()[0])
            pump(lambda: places.Places().all()[0].at > 1)
        self.assertGreater(places.Places().all()[0].at, 1)

    def test_the_very_end_starts_over(self):
        w = self.open(self.album(n=1)[0])
        self.stop_at(w, 39.5)
        w.shut_down()
        w = self.again()
        self.ready(w)
        self.assertEqual(w.player.position_seconds, 0)

    def test_song_deleted_meanwhile_the_next_one_is_ready(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        w._pick_track(1)
        self.assertTrue(pump(lambda: w._path == songs[1] and w._target is None))
        self.stop_at(w, 20)
        w.shut_down()
        os.remove(songs[1])
        w = self.again()
        self.ready(w)
        self.assertEqual((w._path, w.player.position_seconds), (songs[2], 0))

    def test_folder_not_connected_then_it_is(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        self.stop_at(w, 12)
        w.shut_down()
        pump(lambda: not main_window._running)                  # Windows won't rename a folder being read
        os.rename(self.folder("A"), self.folder("unplugged"))
        w = self.again()
        self.assertTrue(pump(lambda: w._waiting is not None))
        self.assertIs(w.song_stack.currentWidget(), w._pages["empty"])
        self.assertIn("isn't there right now", w.empty_error.text())
        w._remember_place()
        self.assertEqual(places.Places().all()[0].song, songs[0])       # nothing is forgotten
        os.rename(self.folder("unplugged"), self.folder("A"))
        w._looked = float("-inf")
        w._check_files()
        self.ready(w)
        self.assertAlmostEqual(w.player.position_seconds, 12, delta=0.2)

    def test_the_folder_of_an_older_version_is_known(self):
        self.album()
        settings.set_last_folder(self.folder("A"))
        w = self.again()
        self.ready(w)
        self.assertEqual(w._queue_folder, self.folder("A"))

    def test_first_start_and_broken_file(self):
        for text in (None, "", "{", "[]", '{"recent": 5}', '{"recent": [{"folder": 1}, null, {"folder": "x"}]}'):
            with self.subTest(text):
                if text is not None:
                    (settings.folder() / "places.json").write_text(text)
                w = self.again()
                self.assertIs(w.song_stack.currentWidget(), w._pages["empty"])
                self.assertIsNone(w._going)
        (settings.folder() / "places.json").write_text(json.dumps(
            {"recent": [{"folder": "x", "whole": 1, "song": "y", "at": float("nan")}] * 2}))
        self.assertEqual([p.at for p in places.Places().all()], [0.0])

    def test_opening_something_else_wins(self):
        self.album("A")
        b = self.album("B")
        self.open(self.folder("A")).shut_down()
        w = self.box.window()
        w.resume()
        w.open_external(b[0])
        self.assertTrue(pump(lambda: w.player.is_playing))
        pump(seconds=0.3)
        self.assertEqual((w._path, w._queue_folder), (b[0], self.folder("B")))

    # --- the last folders -----------------------------------------------------------------------
    def test_every_folder_keeps_its_own_spot(self):
        a, b = self.album("A"), self.album("B")
        w = self.open(self.folder("A"))
        w._pick_track(3)
        self.assertTrue(pump(lambda: w._path == a[3] and w._target is None))
        self.stop_at(w, 15)
        w._open(self.folder("B"))
        self.assertTrue(pump(lambda: w._path == b[0] and w._target is None))
        menu = w._places_menu()
        entries = {x.text(): x for x in menu.actions()}
        self.assertTrue(entries["B"].isChecked())
        self.assertEqual(entries["A"].toolTip(), self.folder("A"))
        entries["A"].trigger()
        self.assertTrue(pump(lambda: w._path == a[3] and w.player.is_playing))
        self.assertGreaterEqual(w.player.position_seconds, 14.5)

    def test_choosing_a_folder_that_is_gone_changes_nothing(self):
        self.album("A")
        b = self.album("B")
        w = self.open(self.folder("A"))
        w._open(self.folder("B"))
        self.assertTrue(pump(lambda: w._path == b[0] and w._target is None))
        shutil.rmtree(self.folder("A"))
        asked = []

        def answer(box):
            asked.append(box.text())
            [x for x in box.buttons() if "off the list" in x.text()][0].click()
        with mock.patch.object(QtWidgets.QMessageBox, "exec", answer):
            w._choose_place(self.folder("A"))
            self.assertTrue(pump(lambda: asked))
        self.assertIn("isn't there", asked[0])
        self.assertEqual([p.folder for p in w.places.folders()], [self.folder("B")])
        self.assertTrue(w.player.is_playing)
        self.assertEqual(w._path, b[0])

    def test_only_so_many_and_clearing_can_be_undone(self):
        p = places.Places()
        for i in range(places.MOST + 5):
            p.remember(places.Place(self.folder(f"f{i}")))
        p.remember(places.Place(""))
        self.assertEqual(len(p.folders()), places.MOST)
        now = p.folders()[0].folder
        had = p.folders()
        p.clear(but=now)
        self.assertEqual([x.folder for x in places.Places().folders()], [now])
        p.bring_back()
        self.assertEqual(sorted(x.folder for x in p.folders()), sorted(x.folder for x in had))
        self.assertFalse(p.can_bring_back())

    # --- favourites -----------------------------------------------------------------------------
    def test_favourites_from_two_folders_play_as_one_list(self):
        a, b = self.album("A"), self.album("B")
        w = self.open(self.folder("A"))
        self.assertFalse(w._places_menu().actions()[0].isEnabled())
        QtTest.QTest.keyClick(w, QtCore.Qt.Key.Key_F)
        self.assertTrue(w.heart_btn._on)
        w._toggle_favourite(b[2])
        w._choose_place("")
        self.assertTrue(pump(lambda: w._queue == [a[0], b[2]] and w.player.is_playing))
        self.assertEqual((w.album_label.text(), w.count_label.text()), ("Favourites", "2 songs"))
        w._next()
        self.assertTrue(pump(lambda: w._path == b[2] and w._target is None))
        self.stop_at(w, 9)
        w.shut_down()
        w = self.again()
        self.ready(w)
        self.assertEqual((w._path, w.album_label.text()), (b[2], "Favourites"))
        self.assertAlmostEqual(w.player.position_seconds, 9, delta=0.2)

    def test_taking_a_favourite_out_can_be_undone_on_the_spot(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        for s in songs:
            w._toggle_favourite(s)
        w._choose_place("")
        self.assertTrue(pump(lambda: w._queue_folder == "" and w.player.is_playing))
        w.tracks.heart.emit(1)
        self.assertEqual(places.Favourites().paths(), [songs[0], *songs[2:]])
        self.assertEqual(w.tracks.count(), 4)                  # the row stays, without its heart
        self.assertFalse(w.tracks.item(1).data(main_window.LOVED_ROLE))
        w.tracks.heart.emit(1)
        self.assertEqual(places.Favourites().paths(), songs)   # back where it was

    def test_a_favourite_that_is_gone_is_skipped_and_kept(self):
        a, b = self.album("A"), self.album("B")
        w = self.open(self.folder("A"))
        for s in (a[0], b[0], a[1]):
            w._toggle_favourite(s)
        shutil.move(self.folder("B"), self.folder("unplugged"))
        w._choose_place("")
        self.assertTrue(pump(lambda: w._queue_folder == "" and w.player.is_playing))
        gone = [w.tracks.item(i).data(main_window.GONE_ROLE) for i in range(3)]
        self.assertEqual(gone, [False, True, False])
        w._next()
        self.assertTrue(pump(lambda: w._path == a[1] and w.player.is_playing))
        with mock.patch.object(main_window, "say") as said:    # clicked on: a quiet line, and the music goes on
            w._pick_track(1)
            self.assertTrue(pump(lambda: w._target is None and w.player.is_playing))
            said.assert_not_called()
        self.assertEqual(w._path, a[1])
        self.assertIn("isn't there right now", w.notice.text())
        self.assertEqual(len(places.Favourites()), 3)
        shutil.move(self.folder("unplugged"), self.folder("B"))
        w._looked = float("-inf")
        w._check_files()
        self.assertTrue(pump(lambda: not w._missing))
        w._pick_track(1)
        self.assertTrue(pump(lambda: w._path == b[0] and w.player.is_playing))

    def test_favourites_that_cannot_be_read_are_never_written_over(self):
        f = settings.folder() / "favourites.m3u8"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("#EXTM3U\n" + self.folder("a.mp3") + "\n", encoding="utf-8")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError):
            loved = places.Favourites()
        self.assertFalse(loved.toggle(self.folder("b.mp3")))
        self.assertEqual(places.Favourites().paths(), [self.folder("a.mp3")])
        loved = places.Favourites()
        with mock.patch.object(Path, "replace", side_effect=PermissionError):
            self.assertFalse(loved.toggle(self.folder("b.mp3")))
        self.assertEqual((len(loved), places.Favourites().paths()), (1, [self.folder("a.mp3")]))

    def test_the_heart_in_a_row_does_not_play_it(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        w.resize(1000, 800)
        self.assertTrue(pump(lambda: w.tracks.isVisible() and w.tracks.viewport().width() > 100))
        r = w.tracks.visualItemRect(w.tracks.item(2))
        port, left = w.tracks.viewport(), QtCore.Qt.MouseButton.LeftButton
        QtTest.QTest.mouseClick(port, left, pos=QtCore.QPoint(port.width() - 14, r.center().y()))
        pump(seconds=0.1)
        self.assertEqual((w.favourites.paths(), w._path), ([songs[2]], songs[0]))
        QtTest.QTest.mouseClick(port, left, pos=QtCore.QPoint(60, r.center().y()))
        self.assertTrue(pump(lambda: w._path == songs[2]))

    def test_a_heart_far_down_does_not_scroll_the_list(self):
        self.album(n=60, seconds=0.5)
        w = self.box.window()
        w._open(self.folder("A"))
        self.ready(w)
        w._stop()
        bar = w.tracks.verticalScrollBar()
        self.assertTrue(pump(lambda: bar.maximum() > 0))
        bar.setValue(bar.maximum())
        w.tracks.heart.emit(55)
        self.assertEqual(bar.value(), bar.maximum())

    # --- a folder that changes while Sloreba is open ----------------------------------------------
    def test_files_that_come_and_go(self):
        songs = self.album()
        w = self.open(self.folder("A"))
        w._pick_track(1)
        self.assertTrue(pump(lambda: w._path == songs[1] and w.player.is_playing and w._decoding is None))
        os.remove(songs[0])
        os.remove(songs[1])                                    # the one playing: it is in memory
        new = song(self.box.dir / "A" / "A5.wav", 5, sr=8000)

        def look():
            w._looked = float("-inf")
            w._check_files()
            self.assertTrue(pump(lambda: not w._looking))
        look()
        self.assertTrue(w.player.is_playing)
        self.assertEqual((w._queue, w._index), ([songs[2], songs[1], songs[3], new], 1))
        self.assertEqual(w.tracks.count(), 4)
        self.assertTrue(w.tracks.item(1).data(main_window.PLAYING_ROLE))
        w._next()
        self.assertTrue(pump(lambda: w._path == songs[3] and w._target is None))
        look()
        self.assertEqual((w._queue, w._index), ([songs[2], songs[3], new], 1))
        self.assertTrue(pump(lambda: not main_window._running))    # Windows keeps a file that is being read
        shutil.rmtree(self.folder("A"))                        # everything
        look()
        self.assertTrue(w.player.is_playing)
        w._next()
        self.assertTrue(pump(lambda: w._target is None))
        self.assertIn(w._path, (songs[3], new))                 # stays, or the next one if it was prepared
        w._remember_place()

    def test_shuffle_keeps_its_order_when_songs_come_and_go(self):
        songs = self.album(n=8)
        settings.put("play/shuffle", True)
        w = self.open(self.folder("A"))
        order = [w._queue[i] for i in w._order]
        out, new = order[4], self.folder("A") + os.sep + "A9.wav"
        w._update_queue([s for s in songs if s != out] + [new], frozenset())
        now = [w._queue[i] for i in w._order]
        self.assertEqual(sorted(w._order), list(range(8)))
        self.assertEqual([p for p in now if p != new], [p for p in order if p != out])
        self.assertEqual(now[0], w._path)


class CompactTest(unittest.TestCase):
    def test_sixteen_bits_come_back_exactly(self):
        rng = np.random.default_rng(0)
        whole = rng.integers(-32768, 32768, (2, 50000)).astype(np.float32) / 32768
        packed = Compact(whole)
        self.assertLess(packed.nbytes, whole.nbytes * 0.51)
        for a, b in ((0, 50000), (0, 0), (4095, 4097), (4096, 8192), (100, 9000), (49990, 50100), (50000, 50010)):
            self.assertTrue(np.array_equal(packed.part(a, b), whole[:, a:b]), (a, b))

    def test_loud_quiet_and_broken_samples(self):
        rng = np.random.default_rng(1)
        level = np.repeat(10 ** (-rng.uniform(-3, 70, 40) / 20), 4096)
        audio = (rng.uniform(-1, 1, (2, level.size)) * level).astype(np.float32)
        off = np.abs(Compact(audio).part(0, level.size) - audio).max(axis=0).reshape(40, -1).max(axis=1)
        loudest = np.abs(audio).max(axis=0).reshape(40, -1).max(axis=1)
        self.assertLess(20 * np.log10((off / loudest).max()), -90)
        odd = np.zeros((2, 5000), np.float32)
        odd[0, 5], odd[1, 6], odd[0, 7] = 1.0, np.nan, 0.5
        got = Compact(odd).part(0, 5000)
        self.assertEqual((got[0, 5], got[1, 6], got[0, 7]), (1.0, 0.0, 0.5))

    def test_more_than_sixteen_bits_stay_as_they_are(self):
        from pedalboard.io import AudioFile

        from src.audio_io import compact, load_audio

        with Sandbox() as box:
            for name, bits, packed in (("a.wav", 16, True), ("b.wav", 24, False), ("c.flac", 24, False),
                                       ("d.flac", 16, True), ("e.wav", 32, False), ("f.mp3", None, True)):
                path = str(box.dir / name)
                more = {"bit_depth": bits} if bits else {"quality": "320K"}
                with AudioFile(path, "w", samplerate=44100, num_channels=2, **more) as f:
                    f.write(np.zeros((2, 44100), np.float32) + 0.1)
                self.assertEqual(isinstance(compact(path, load_audio(path)[0]), Compact), packed, name)


if __name__ == "__main__":
    unittest.main()
