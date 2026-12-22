"""The whole window with a pretend sound card: losing the device, fast clicking, saving, quitting."""

from __future__ import annotations

import threading
import time
import unittest
from unittest import mock

from PySide6 import QtCore, QtTest, QtWidgets

from src import main_window, settings
from src.audio_io import load_audio

from .fakes import Sandbox, pump, song

Key = QtCore.Qt.Key


class WindowTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)

    def album(self, name="A", n=4, seconds=6.0):
        return [song(self.box.dir / name / f"{i} {name}{i}.wav", seconds) for i in range(1, n + 1)]

    def open(self, path):
        w = self.box.window(path)
        self.assertTrue(pump(lambda: w.player.is_playing and w._target is None), "the song never started")
        return w

    # --- sound device ------------------------------------------------------------------------
    def test_device_lost_then_another_takes_over(self):
        w = self.open(self.album(seconds=40)[0])
        old = w.player._stream
        self.box.card.present = False
        self.assertTrue(pump(lambda: not w.player.is_playing), "still says it plays")
        self.assertFalse(w.notice.isHidden())
        self.box.card.present = True
        w._toggle_play()
        at = w.player.position_seconds
        self.assertTrue(pump(lambda: w.player.position_seconds > at + 0.2), "no sound after reconnecting")
        self.assertIsNot(w.player._stream, old)
        self.assertTrue(w.notice.isHidden())

    def test_no_device_still_opens_and_can_save(self):
        self.box.card.present = False
        w = self.box.window(self.album(n=1)[0])
        self.assertTrue(pump(lambda: w.song_stack.currentWidget() is w._pages["loaded"]), "stuck on Opening")
        self.assertFalse(w.notice.isHidden())
        w._save()
        self.assertTrue(pump(lambda: w._saved_path is not None))
        self.assertTrue(w._saved_path.exists())

    def test_silence_at_volume_zero_keeps_moving(self):
        w = self.open(self.album(seconds=40)[0])
        w.volume_btn.set_volume(0)
        at = w.player.position_seconds
        self.assertTrue(pump(lambda: w.player.position_seconds > at + 0.3))
        self.assertEqual(settings.get("play/volume"), 0.0)

    # --- choosing songs ----------------------------------------------------------------------
    def slow_loading(self, seconds=0.25):
        def slow(path):
            time.sleep(seconds)
            return load_audio(path)
        p = mock.patch.object(main_window, "load_audio", slow)
        p.start()
        self.addCleanup(p.stop)

    def test_last_click_wins(self):
        self.slow_loading()
        w = self.open(self.album(seconds=40)[0])
        w._pick_track(1)
        w._pick_track(3)
        self.assertTrue(pump(lambda: w._title.endswith("A4")))
        self.assertEqual(w._index, 3)

    def test_another_folder_while_loading(self):
        self.slow_loading()
        self.album("A")
        self.album("B", 3)
        w = self.box.window()
        w._open(str(self.box.dir / "A"))
        w._open(str(self.box.dir / "B"))
        self.assertTrue(pump(lambda: w.player.is_playing))
        self.assertEqual((w._title, w._index, w.album_label.text(), w.tracks.count()), ("1 B1", 0, "B", 3))

    def test_results_arrive_on_the_window_thread(self):
        seen = []
        real = main_window.MainWindow._decoded

        def spy(self_, *a):
            seen.append(threading.current_thread() is threading.main_thread())
            real(self_, *a)
        with mock.patch.object(main_window.MainWindow, "_decoded", spy):
            self.open(self.album()[0])
        self.assertTrue(seen and all(seen))

    def test_plays_on_and_skips_unreadable(self):
        self.album(n=3, seconds=1)
        (self.box.dir / "A" / "1 A1.wav").write_bytes(b"not audio")
        w = self.box.window(self.box.dir / "A")
        self.assertTrue(pump(lambda: w._title == "2 A2"), "didn't skip the broken first song")
        w._set(reverb=0.5)
        self.assertTrue(pump(lambda: w._title == "3 A3", 10), "didn't go on to the next song")
        self.assertEqual(w.params.reverb, 0.5)
        self.assertTrue(pump(lambda: not w.player.is_playing, 10))        # end of the album

    def test_only_broken_songs_ends_with_a_message(self):
        for n in "123":
            (self.box.dir / "X").mkdir(exist_ok=True)
            (self.box.dir / "X" / f"{n}.wav").write_bytes(b"junk")
        settings.put("play/repeat", "all")
        w = self.box.window(self.box.dir / "X")
        self.assertTrue(pump(lambda: not w.empty_error.isHidden()))

    # --- shuffle and repeat --------------------------------------------------------------------
    def test_shuffle_plays_every_song_once(self):
        settings.put("play/shuffle", True)
        songs = self.album(n=6, seconds=30)
        w = self.open(songs[2])
        seen = [w._index]
        while (following := w._following()) is not None:
            w._next()
            self.assertTrue(pump(lambda f=following: w._index == f and w._target is None))
            seen.append(w._index)
        self.assertEqual((seen[0], sorted(seen)), (2, list(range(6))))

    def test_repeat_one_and_all(self):
        w = self.open(self.album(n=2, seconds=0.5)[1])
        settings.put("play/repeat", "one")
        starts = []
        play = w._start_playing
        w._start_playing = lambda: (starts.append(w._title), play())
        self.assertTrue(pump(lambda: len(starts) >= 3), "didn't repeat the song")
        self.assertEqual(set(starts), {"2 A2"})
        settings.put("play/repeat", "all")
        self.assertTrue(pump(lambda: w._title == "1 A1"))

    # --- text from songs -------------------------------------------------------------------------
    def test_song_text_is_never_html_and_never_widens_the_window(self):
        w = self.open(self.album(n=1)[0])
        evil = '<img src="file:///x.png">' + "W" * 200
        before = w._pages["loaded"].minimumSizeHint().width()
        w._on_loaded((w._path, w._audio, w._sr, (evil, "An artist, " * 40)))
        self.assertEqual(w.title_label.textFormat(), QtCore.Qt.TextFormat.PlainText)
        self.assertLessEqual(w._pages["loaded"].minimumSizeHint().width(), before)

    # --- keyboard ----------------------------------------------------------------------------------
    def test_keys_go_to_the_focused_control_first(self):
        w = self.open(self.album(seconds=60)[0])
        QtTest.QTest.keyClick(w, Key.Key_Space)
        self.assertFalse(w.player.is_playing)
        w.speed.slider.setFocus()
        before = w.params.speed
        QtTest.QTest.keyClick(w.speed.slider, Key.Key_Right)
        self.assertGreater(w.params.speed, before)
        chip = w.preset_buttons["Nightcore"]
        chip.setFocus()
        QtTest.QTest.keyClick(chip, Key.Key_Return)
        self.assertEqual(w.params.speed, 1.3)
        self.assertFalse(w.player.is_playing)
        w.tracks.setFocus()
        QtTest.QTest.keyClick(w.tracks, Key.Key_Space)
        self.assertTrue(w.player.is_playing)

    # --- saving and quitting -------------------------------------------------------------------------
    def slow_render(self):
        def slow(audio, sr, params, progress, cancelled):
            for _ in range(40):
                if cancelled():
                    return None
                time.sleep(0.01)
            return audio[:, :sr]
        p = mock.patch.object(main_window, "render", slow)
        p.start()
        self.addCleanup(p.stop)

    def test_save_keeps_showing_when_the_song_changes(self):
        self.slow_render()
        w = self.open(self.album(seconds=40)[0])
        w._save()
        w._next()
        self.assertTrue(pump(lambda: w._title == "2 A2"))
        self.assertEqual(w.save_stack.currentIndex(), 1)
        self.assertTrue(pump(lambda: w.save_stack.currentIndex() == 2))
        self.assertIn("1 A1", w._saved_path.name)

    def test_cancel_leaves_no_file(self):
        self.slow_render()
        w = self.open(self.album()[0])
        w._save()
        pump(seconds=0.05)
        w._cancel_save()
        self.assertTrue(pump(lambda: not w._saving()))
        self.assertEqual(w.save_stack.currentIndex(), 0)
        self.assertEqual(list((self.box.dir / "saved").glob("*")), [])

    def test_quit_while_saving_asks_and_finishes(self):
        self.slow_render()
        w = self.open(self.album()[0])
        w._save()
        quits = []
        w.quitting.connect(lambda: quits.append(True))

        def answer():
            box = QtWidgets.QApplication.activeModalWidget()
            next(b for b in box.buttons() if b.text().startswith("Finish")).click()
        QtCore.QTimer.singleShot(50, answer)
        w.close()
        self.assertEqual(quits, [])
        self.assertTrue(pump(lambda: bool(quits)))
        self.assertEqual(len(list((self.box.dir / "saved").glob("*.mp3"))), 1)

    def test_closing_goes_to_the_tray_and_quit_quits(self):
        w = self.open(self.album(seconds=40)[0])
        w.tray = mock.Mock()
        w.close()
        self.assertTrue(w.isHidden() and w.player.is_playing)
        w._show_mini()
        self.assertTrue(w.mini.isVisible())
        w.bring_forward()
        self.assertTrue(w.isVisible() and not w.mini.isVisible())
        quits = []
        w.quitting.connect(lambda: quits.append(True))
        w.quit()
        self.assertEqual(quits, [True])


if __name__ == "__main__":
    unittest.main()
