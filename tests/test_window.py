"""The whole window with a pretend sound card: losing the device, fast clicking, saving, quitting."""

from __future__ import annotations

import gc
import os
import sys
import threading
import time
import unittest
import weakref
from unittest import mock

import numpy as np
from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from src import main_window, settings
from src.audio_io import load_audio
from src.dsp import Moment
from src.widgets import loudness, load_font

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
        self.assertTrue(pump(lambda: settings.get("play/volume") == 0.0))

    def test_a_paused_app_lets_go_of_the_sound_card(self):
        with mock.patch("src.player.REST_AFTER", 0.3):
            w = self.open(self.album(seconds=120)[0])
            pump(seconds=0.6)
            self.assertIsNotNone(w.player._stream)            # never while it plays
            w._toggle_play()
            self.assertTrue(pump(lambda: w.player._stream is None))
            at = w.player.position_seconds
            w._toggle_play()
            self.assertTrue(pump(lambda: w.player.position_seconds > at + 0.2))
            w._toggle_play()
            self.assertTrue(pump(lambda: w.player._stream is None))
            looked = []
            self.box.card.name = "headphones"                 # plugged in meanwhile
            with mock.patch("src.player._refresh_devices", lambda: looked.append(1)):
                w._toggle_play()
            self.assertEqual((looked, w.player._stream_device), ([1], "headphones"))

    def test_the_fade_time_can_be_read(self):
        w = self.open(self.album(seconds=40)[0])
        w._add_moment("underwater")
        pump(seconds=0.1)
        edit = w.ed_fade.lineEdit()
        self.assertGreater(edit.width(), edit.fontMetrics().horizontalAdvance(edit.text()))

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

    def test_pause_while_a_song_is_being_opened_counts(self):
        songs = self.album(n=3)
        for press, plays in ((["_toggle_play"], False), (["_toggle_play"] * 2, True), (["_stop"], False)):
            with self.subTest(press):
                w = self.open(songs[0])
                w._prefetched = None

                def slow(path, *more):
                    time.sleep(0.2)
                    return load_audio(path)
                with mock.patch.object(main_window, "load_audio", slow):
                    w._play_at(2)
                    self.assertIsNotNone(w._target)
                    for name in press:
                        getattr(w, name)()
                    self.assertTrue(pump(lambda: w._target is None))
                self.assertEqual((w._path, w.player.is_playing), (songs[2], plays))

    def test_choosing_a_song_works_on_a_computer_without_any(self):
        from src.main_window import LibraryDialog

        w = self.box.window()
        with mock.patch.object(LibraryDialog, "_cache", None), \
                mock.patch.object(main_window, "scan_library", lambda dirs: time.sleep(0.1) or []), \
                mock.patch.object(LibraryDialog, "exec", lambda d: 0):
            w._choose_song()                                  # closed before the search is over
            self.assertTrue(pump(lambda: LibraryDialog._cache == [] and not main_window._running))
            dialog = LibraryDialog(w)
            self.assertIn("No songs found", dialog.message.text())
            self.assertTrue(pump(lambda: not main_window._running))
            dialog.deleteLater()

    def test_space_does_not_cancel_the_first_song(self):
        path = self.album(n=1)[0]
        w = self.box.window()

        def slow(path, *more):
            time.sleep(0.2)
            return load_audio(path)
        with mock.patch.object(main_window, "load_audio", slow):
            w._open(path)
            w._toggle_play()
            self.assertTrue(pump(lambda: w.player.is_playing))

    def test_a_jump_shows_at_once(self):
        w = self.open(self.album(seconds=240)[0])
        w._toggle_play()
        before = w.pos_label.text()
        w._nudge(30)
        self.assertNotEqual(w.pos_label.text(), before)
        w.mini.show()
        w.mini.seek.emit(0.5)
        self.assertAlmostEqual(w.mini.line.fraction, 0.5, places=2)

    def test_opens_in_the_middle_of_the_screen(self):
        settings.put("window/size", "900,600")
        w = self.box.window()
        room = QtGui.QGuiApplication.primaryScreen().availableGeometry()
        off = w.geometry().center() - room.center()
        self.assertLessEqual(max(abs(off.x()), abs(off.y())), 2)
        self.assertTrue(room.contains(w.geometry()))

    def test_long_album_names_end_in_dots_inside_their_box(self):
        load_font()
        w = self.open(self.album("A rather long album name here (Deluxe Edition)")[0])
        pump(seconds=0.1)
        inner = w.album_label._label
        self.assertTrue(inner.text().endswith("…"))
        self.assertLessEqual(inner.fontMetrics().horizontalAdvance(inner.text()), inner.width())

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
        w = self.open(self.album(n=2, seconds=4)[1])
        settings.put("play/repeat", "one")
        starts = []
        play = w._start_playing
        w._start_playing = lambda: (starts.append(w._title), play())
        self.assertTrue(pump(lambda: len(starts) >= 3), "didn't repeat the song")
        self.assertEqual(set(starts), {"2 A2"})
        settings.put("play/repeat", "all")
        self.assertTrue(pump(lambda: w._title == "1 A1"))

    def test_a_big_folder_opens_at_once(self):
        w = self.open(self.album(n=1)[0])
        songs = [f"{i:03d} - Song {i}.mp3" for i in range(3000)]
        before = time.process_time()
        w._set_queue(songs, "Big")
        self.assertLess(time.process_time() - before, 2.0)               # it was half a minute
        self.assertEqual(w.tracks.item(7).text(), "Song 7")
        w._set_queue(["7 Rings.mp3", "Other.mp3", "More.mp3"], "Not numbered")
        self.assertEqual(w.tracks.item(0).text(), "7 Rings")

    # --- waveform ------------------------------------------------------------------------------------
    def test_a_slider_does_not_redraw_the_waveform(self):
        w = self.open(self.album(n=1, seconds=40)[0])
        w.show()
        self.assertFalse(w.wave.isVisible(), "only there to place effects by")
        w._set_moments((Moment("underwater", 3.0, 4.0),))
        self.assertTrue(pump(lambda: w.wave._drawn is not None))
        with mock.patch.object(w.wave, "_draw", side_effect=w.wave._draw) as draw:
            for bass in (0.1, 0.2, 0.3):
                w._set(bass=bass)
                pump(seconds=0.1)
            draw.assert_not_called()
            w._set_moments((Moment("underwater", 1.0, 2.0),))            # this one does show in it
            self.assertTrue(pump(lambda: draw.called))

    def test_loudness_is_measured_part_by_part_with_the_same_result(self):
        x = np.random.default_rng(3).normal(0, 0.2, (2, 480 * 700 + 123)).astype(np.float32)
        whole = np.sqrt((np.abs(x).max(axis=0)[:480 * 700].reshape(480, -1) ** 2).mean(axis=1))
        np.testing.assert_allclose(loudness(x), whole / whole.max(), rtol=1e-5)
        self.assertEqual(len(loudness(x[:, :100])), 0)                   # too short for a picture
        self.assertEqual(loudness(np.zeros((2, 48000), np.float32)).max(), 0)

    # --- text from songs -------------------------------------------------------------------------
    def test_song_text_is_never_html_and_never_widens_the_window(self):
        w = self.open(self.album(n=1)[0])
        evil = '<img src="file:///x.png">' + "W" * 200
        before = w._pages["loaded"].minimumSizeHint().width()
        w._on_loaded((w._path, w._audio, w._sr, (evil, "An artist, " * 40), loudness(w._audio), None))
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
            return audio.part(0, sr)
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
        self.assertTrue(pump(lambda: not w.saving()))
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

    # --- found in review before 0.9.0 --------------------------------------------------------
    def broken(self, name, i):
        path = self.box.dir / name / f"{i} {name}{i}.wav"
        path.write_bytes(b"not audio")
        return str(path)

    def no_dialogs(self):
        p = mock.patch.object(main_window, "say")
        said = p.start()
        self.addCleanup(p.stop)
        return said

    def test_broken_last_song_stops_quietly(self):
        said = self.no_dialogs()
        self.album(n=2, seconds=1)
        self.broken("A", 2)
        w = self.box.window(self.box.dir / "A")
        self.assertTrue(pump(lambda: not w.notice.isHidden()))
        with mock.patch.object(w, "_decode", side_effect=AssertionError("keeps trying again")) as decode:
            pump(seconds=0.6)
        decode.assert_not_called()
        self.assertFalse(w.player.is_playing)
        self.assertEqual(w._index, 0)
        said.assert_not_called()

    def test_broken_song_with_repeat_all_plays_the_others(self):
        said = self.no_dialogs()
        self.album(n=2, seconds=1)
        self.broken("A", 2)
        settings.put("play/repeat", "all")
        w = self.open(str(self.box.dir / "A"))
        starts = []
        play = w._start_playing
        w._start_playing = lambda: (starts.append(w._title), play())
        self.assertTrue(pump(lambda: len(starts) >= 2, 10))
        self.assertEqual(set(starts), {"1 A1"})
        said.assert_not_called()

    def test_next_and_previous_get_past_a_broken_song(self):
        said = self.no_dialogs()
        self.album(n=3, seconds=60)
        self.broken("A", 2)
        w = self.open(str(self.box.dir / "A" / "1 A1.wav"))
        w._next()
        self.assertTrue(pump(lambda: w._title == "3 A3" and w.player.is_playing))
        w.player.seek(0)
        w._previous()
        self.assertTrue(pump(lambda: w._title == "1 A1" and w.player.is_playing))
        said.assert_not_called()

    def test_next_onto_a_broken_last_song_keeps_playing(self):
        said = self.no_dialogs()
        self.album(n=3, seconds=60)
        self.broken("A", 1)
        self.broken("A", 3)
        w = self.open(str(self.box.dir / "A" / "2 A2.wav"))
        for step in (w._next, w._previous):
            w.notice.hide()
            step()
            self.assertTrue(pump(lambda: not w.notice.isHidden()))
            self.assertEqual((w._title, w._index, w.player.is_playing), ("2 A2", 1, True))
        w._toggle_play()                                     # paused: stays paused
        w.notice.hide()
        w._next()
        self.assertTrue(pump(lambda: not w.notice.isHidden()))
        self.assertFalse(w.player.is_playing)
        said.assert_not_called()

    def test_clicking_a_broken_song_says_so(self):
        said = self.no_dialogs()
        self.album(n=2, seconds=60)
        self.broken("A", 2)
        w = self.open(str(self.box.dir / "A" / "1 A1.wav"))
        w._pick_track(1)
        self.assertTrue(pump(lambda: said.called))
        self.assertEqual(w._index, 0)

    def test_list_shows_the_new_album_at_once(self):
        self.album("A", 8, 60)
        self.album("B", 2, 60)
        w = self.open(str(self.box.dir / "A"))
        self.slow_loading()
        w._open(str(self.box.dir / "B"))
        self.assertEqual(w.tracks.count(), 2)
        w._pick_track(7)                                     # a click that was already on its way
        self.assertTrue(pump(lambda: w._title == "1 B1" and w.player.is_playing))

    def test_modes_after_the_end_start_nothing(self):
        w = self.open(self.album(n=2, seconds=1)[1])
        self.assertTrue(pump(lambda: not w.player.is_playing))
        pump(seconds=0.3)
        w._toggle_shuffle()
        w._cycle_repeat()
        pump(seconds=0.4)
        self.assertEqual((w._title, w.player.is_playing), ("2 A2", False))
        w._toggle_play()                                     # and play starts it over
        self.assertTrue(w.player.is_playing)

    def test_next_on_the_only_song_keeps_its_moments(self):
        settings.put("play/repeat", "all")
        w = self.open(self.album(n=1, seconds=60)[0])
        w._add_moment("underwater")
        self.assertEqual(len(w.params.moments), 1)
        w._next()
        w._previous()
        pump(seconds=0.2)
        self.assertEqual(len(w.params.moments), 1)

    def test_reopening_cancels_finish_then_quit(self):
        self.slow_render()
        songs = self.album(seconds=60)
        w = self.open(songs[0])
        w._save()
        w._quit_after_save = True
        w.hide()
        quits = []
        w.quitting.connect(lambda: quits.append(True))
        w.open_external(songs[1])
        self.assertTrue(pump(lambda: not w.saving()))
        pump(seconds=0.1)
        self.assertEqual(quits, [])

    def test_saved_songs_leave_memory(self):
        w = self.open(self.album(n=4, seconds=20)[0])
        w._save()
        self.assertTrue(pump(lambda: not w.saving(), 20))
        old = weakref.ref(w._audio)
        w._pick_track(3)
        self.assertTrue(pump(lambda: w._title == "4 A4"))
        pump(seconds=0.2)
        gc.collect()
        self.assertIsNone(old())
        self.assertEqual(len(main_window._running), 0)

    def test_volume_drag_is_stored_once(self):
        w = self.open(self.album(seconds=60)[0])
        with mock.patch.object(settings, "put", wraps=settings.put) as put:
            for v in range(100, 20, -2):
                w.volume_btn.slider.setValue(v)
            self.assertEqual(put.call_count, 0)
            w.shut_down()
        self.assertEqual(settings.get("play/volume"), 0.22)

    def test_volume_wheel(self):
        w = self.box.window()

        def wheel(x, y):
            QtWidgets.QApplication.sendEvent(w.volume_btn, QtGui.QWheelEvent(
                QtCore.QPointF(5, 5), QtCore.QPointF(5, 5), QtCore.QPoint(), QtCore.QPoint(x, y),
                QtCore.Qt.MouseButton.NoButton, QtCore.Qt.KeyboardModifier.NoModifier,
                QtCore.Qt.ScrollPhase.NoScrollPhase, False))
        for _ in range(20):
            wheel(0, -6)
        wheel(120, 0)
        self.assertEqual(w.volume_btn.slider.value(), 95)

    def test_logging_off_never_asks(self):
        self.slow_render()
        w = self.open(self.album(seconds=60)[0])
        w._save()
        w.session_ends()
        with mock.patch.object(QtWidgets.QMessageBox, "exec", side_effect=AssertionError("asked")):
            w.close()
        self.assertTrue(w._closing)

    def test_a_cancelled_log_off_changes_nothing_later(self):
        self.slow_render()
        w = self.open(self.album(seconds=60)[0])
        w._save()
        w.session_ends()
        w._session_end -= 60                                 # a minute ago, and we are still here
        with mock.patch.object(w, "quit") as asks:
            w.close()
        asks.assert_called_once()
        self.assertFalse(w._closing)

    def test_show_in_folder_falls_back_to_the_folder(self):
        w = self.open(self.album(seconds=60)[0])
        w._saved_path = self.box.dir / "a, b.mp3"
        opened, started = [], []
        fake = sys.executable, ["-c", "raise SystemExit(1)"]
        start = QtCore.QProcess.start

        class Bus(QtCore.QProcess):
            def start(self, program, args):
                started.extend([program, *args])
                start(self, *fake)

        with mock.patch("src.main_window.WINDOWS", False), mock.patch.object(QtCore, "QProcess", Bus), \
                mock.patch.object(QtGui.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile())):
            w._show_saved()
            self.assertTrue(pump(lambda: opened, 20))
        self.assertEqual(os.path.normpath(opened[0]), str(self.box.dir))
        self.assertTrue(started[-2].endswith("/a%2C%20b.mp3"), started)

    def test_maximized_window_comes_back_maximized(self):
        w = self.box.window()
        w.setWindowState(QtCore.Qt.WindowState.WindowMaximized | QtCore.Qt.WindowState.WindowMinimized)
        w.bring_forward()
        self.assertEqual(w.windowState() & ~QtCore.Qt.WindowState.WindowActive, QtCore.Qt.WindowState.WindowMaximized)

    def test_sound_follows_newly_plugged_headphones(self):
        w = self.open(self.album(seconds=120)[0])
        opened = self.box.card.opened
        self.box.card.name = "headphones"
        self.assertTrue(pump(lambda: self.box.card.opened == opened + 1))
        at = w.player.position_seconds
        self.assertTrue(pump(lambda: w.player.position_seconds > at + 0.2))
        self.assertEqual(self.box.card.opened, opened + 1)

    def test_licences_link_opens_the_licences(self):
        from src.about import AboutDialog

        opened = []
        with mock.patch.object(QtGui.QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile())):
            dlg = AboutDialog()
            next(b for b in dlg.findChildren(QtWidgets.QPushButton) if b.text() == "Licences").click()
        self.assertTrue(opened[0].endswith("LICENSE"), opened)


if __name__ == "__main__":
    unittest.main()
