"""The words of songs: read from files as people write them, kept with the song, and followed while it plays."""

from __future__ import annotations

import threading
import unittest
from unittest import mock

from PySide6 import QtCore, QtGui, QtTest

from src import lyrics
from src.lyrics import Verse, parse

from .fakes import Sandbox, pump, song

TIMED = "[ar:Ferns]\r\n[offset:500]\r\n[00:12.50]Slow <00:13.00>down\r\n[01:05.2][00:30:25]Stay\r\n[00:20]\r\n"


class ReadTest(unittest.TestCase):              # the same cases as on the phone: LyricsTest.kt
    def test_lines_with_times(self):
        words = parse(TIMED)
        self.assertTrue(words.timed)
        self.assertEqual([v.text for v in words.lines], ["Slow down", "", "Stay", "Stay"])
        for v, at in zip(words.lines, (12, 19.5, 29.75, 64.7)):
            self.assertAlmostEqual(v.at, at)

    def test_which_line_is_sung(self):
        words = parse(TIMED)
        self.assertEqual([words.at(t) for t in (0, 12, 25, 500)], [-1, 0, 1, 3])

    def test_plain_text(self):
        words = parse("\ufeff\n\nOne [x2]\n\n\n\nTwo: three\n\n")
        self.assertFalse(words.timed)
        self.assertEqual(words.lines, (Verse(None, "One [x2]"), Verse(None, ""), Verse(None, "Two: three")))
        self.assertEqual(words.at(10), -1)

    def test_no_words(self):
        for text in ("", " \n ", "[ar:Ferns]\n[ti:Harbour]", "ID3\0\1abc", "[offset:nan]"):
            self.assertIsNone(parse(text), text)

    def test_old_and_new_ways_to_write_letters(self):
        for kind in ("utf-8", "utf-16", "cp1252"):
            self.assertEqual(lyrics.decode("Été".encode(kind)), "Été")


class SongTest(unittest.TestCase):
    def setUp(self):
        self.box = Sandbox()
        self.box.__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)
        self.path = song(self.box.dir / "A" / "1.wav", 60)

    def open(self):
        w = self.box.window(self.path)
        self.assertTrue(pump(lambda: w._audio is not None))
        w.player.pause()
        return w

    def test_where_they_come_from(self):
        self.assertEqual(lyrics.of(self.path, "1", None, 60), (None, False))
        (self.box.dir / "A" / "1.lrc").write_text("Beside it")
        self.assertEqual(lyrics.of(self.path, "1", None, 60)[0].lines[0].text, "Beside it")
        self.assertTrue(lyrics.keep("1", None, 60.2, "My own"))
        words, mine = lyrics.of("/moved/1.wav", "1", None, 60)
        self.assertEqual((words.lines[0].text, mine), ("My own", True), "also when the file has moved")
        lyrics.remove("1", None, 60)
        self.assertFalse(lyrics.of(self.path, "1", None, 60)[1])
        self.assertFalse(lyrics.keep("1", None, 60, "[ar:nothing]"))

    def test_inside_the_songs_file(self):
        from mutagen.id3 import USLT
        from mutagen.mp3 import MP3

        path = song(self.box.dir / "B" / "2.mp3", 3, 44100)
        file = MP3(path)
        file.add_tags()
        file.tags.add(USLT(encoding=3, lang="eng", desc="", text=TIMED))
        file.save()
        self.assertTrue(lyrics.of(path, "2", None, 3)[0].timed)

    def test_reading_along(self):
        w = self.open()
        QtTest.QTest.keyClick(w, QtCore.Qt.Key.Key_Escape)
        self.assertFalse(w.reading)
        lrc = self.box.dir / "x.lrc"
        lrc.write_text("".join(f"[00:{s:02}.00]Line {s}\n" for s in range(0, 60, 5)))
        w._open(str(lrc))                                    # dropped on the window
        self.assertTrue(w.reading)
        self.assertTrue(w.words.isVisible() and w.play_btn.isVisible())
        self.assertFalse(w.ring.isVisible() or w.controls.isVisible() or w.dock.isVisible())
        w._seek(31 / 60)
        self.assertEqual(w.words.line, 6)
        pump(seconds=0.4)                                    # it glides there
        middle = w.words.rect().center()
        QtTest.QTest.mouseClick(w.words, QtCore.Qt.MouseButton.LeftButton, pos=middle + QtCore.QPoint(0, 55))
        self.assertAlmostEqual(w.player.position_seconds, 35, delta=0.5)
        QtTest.QTest.keyClick(w, QtCore.Qt.Key.Key_L)
        self.assertTrue(w.ring.isVisible() and w.controls.isVisible() and not w.reading)
        w._remove_lyrics()
        self.assertTrue(pump(lambda: w._words is None))

    def test_words_given_while_it_still_looks_stay(self):
        go, looked = threading.Event(), threading.Event()
        self.addCleanup(go.set)

        def of(*_args):
            go.wait(10)
            looked.set()
            return None, False
        lrc = self.box.dir / "x.lrc"
        lrc.write_text("[00:01.00]Mine")
        with mock.patch("src.lyrics.of", of):
            w = self.open()
            w._open(str(lrc))
            go.set()
            self.assertTrue(pump(looked.is_set))
            pump(seconds=0.1)
        self.assertTrue(w.reading and w._words_mine)

    def test_pasted(self):
        w = self.open()
        with mock.patch("src.main_window.say") as say:
            QtGui.QGuiApplication.clipboard().setText("")
            w._paste_lyrics()
            say.assert_called_once()
            QtGui.QGuiApplication.clipboard().setText("Some moments\nneed a slower song")
            w._paste_lyrics()
            say.assert_called_once()
        self.assertTrue(w.reading and w._words_mine)
        self.assertEqual(w._next_look(True), w._next_look(True))

    def test_the_next_song_has_none(self):
        other = song(self.box.dir / "A" / "2.wav", 60)
        w = self.open()
        w._give_lyrics("One\nTwo", "")
        w._open(other)
        self.assertTrue(pump(lambda: w._path == other))
        self.assertFalse(w.reading)
        self.assertTrue(w.ring.isVisible())


if __name__ == "__main__":
    unittest.main()
