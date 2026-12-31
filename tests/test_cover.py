"""Covers and pictures: found in every kind of tag, never a reason to fail, and easy to read words on."""

from __future__ import annotations

import base64
import struct
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtGui

from src import art, cover, settings
from src.themes import contrast, included

from .fakes import Sandbox, app, pump, song
from .test_themes import rgb


def picture(color: str = "#cc3344", side: int = 300, kind: str = "PNG") -> bytes:
    app()
    image = QtGui.QImage(side, side, QtGui.QImage.Format.Format_RGB32)
    image.fill(QtGui.QColor(color))
    data = QtCore.QBuffer()
    data.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    image.save(data, kind)
    return bytes(data.data().data())


def tag_id3(path: str, *pictures: tuple[int, bytes]) -> None:
    from mutagen import File
    from mutagen.id3 import APIC

    f = File(path)
    if f.tags is None:
        f.add_tags()
    for i, (kind, data) in enumerate(pictures):
        f.tags.add(APIC(3, "image/png", kind, str(i), data))
    f.save()


def flac_picture(data: bytes, kind: int = 3):
    from mutagen.flac import Picture

    p = Picture()
    p.type, p.mime, p.data = kind, "image/png", data
    return p


class TagsTest(unittest.TestCase):
    def setUp(self) -> None:
        sandbox = Sandbox()
        self.dir = sandbox.__enter__().dir
        self.addCleanup(sandbox.__exit__)

    def test_mp3_wav_and_aiff(self):
        for kind in ("mp3", "wav", "aiff"):
            path = song(self.dir / f"a.{kind}", sr=44100)
            self.assertIsNone(cover.read(path), kind)
            tag_id3(path, (4, picture("#0000ff")), (3, picture("#ff0000")))
            self.assertEqual(cover.read(path).pixelColor(5, 5).name(), "#ff0000", f"{kind}: the front, not the back")

    def test_flac_and_ogg(self):
        from mutagen import File

        path = song(self.dir / "a.flac", sr=44100)
        f = File(path)
        f.add_picture(flac_picture(picture("#00ff00")))
        f.save()
        self.assertEqual(cover.read(path).pixelColor(5, 5).name(), "#00ff00")
        path = song(self.dir / "a.ogg", sr=44100)
        f = File(path)
        f["metadata_block_picture"] = [base64.b64encode(flac_picture(picture("#0000ff")).write()).decode()]
        f.save()
        self.assertEqual(cover.read(path).pixelColor(5, 5).name(), "#0000ff")

    def test_m4a_and_wma(self):
        """The tests can't write these files, so the tags are stood in for."""
        from mutagen.asf import ASFByteArrayAttribute, ASFTags
        from mutagen.mp4 import MP4Cover, MP4Tags

        data = picture("#123456")
        mp4 = MP4Tags()
        mp4["covr"] = [MP4Cover(data, MP4Cover.FORMAT_PNG)]
        asf = ASFTags()
        asf["WM/Picture"] = [ASFByteArrayAttribute(
            b"\x03" + struct.pack("<I", len(data)) + "image/png\0".encode("utf-16-le") + "\0".encode("utf-16-le") + data)]
        for tags in (mp4, asf):
            with mock.patch("mutagen.File", lambda path, t=tags: mock.Mock(spec=["tags"], tags=t)):
                self.assertEqual(cover.read("x").pixelColor(5, 5).name(), "#123456", type(tags).__name__)

    def test_a_bad_picture_is_no_picture(self):
        self.assertIsNone(cover.read(str(self.dir / "nothing.mp3")))
        for i, data in enumerate((b"", b"not a picture", picture()[:40], picture(side=8))):
            path = song(self.dir / f"{i}.mp3", sr=44100)
            tag_id3(path, (3, data))
            self.assertIsNone(cover.read(path), i)
        with mock.patch.object(cover, "LARGEST", 10):
            path = song(self.dir / "big.mp3", sr=44100)
            tag_id3(path, (3, picture()))
            self.assertIsNone(cover.read(path))
        with mock.patch.object(cover, "MOST_PIXELS", 1000):
            self.assertIsNone(cover.read(path))

    def test_a_large_one_is_opened_small(self):
        path = song(self.dir / "a.mp3", sr=44100)
        tag_id3(path, (3, picture(side=2000, kind="JPG")))
        self.assertEqual(cover.read(path).size(), QtCore.QSize(cover.WIDTH, cover.WIDTH))


class PlayerTest(unittest.TestCase):
    def test_each_song_has_its_own_or_none(self):
        with Sandbox() as sandbox:
            first = song(sandbox.dir / "A" / "1.mp3", 3, 44100)
            song(sandbox.dir / "A" / "2.mp3", 3, 44100)
            tag_id3(first, (3, picture("#ff2020")))
            w = sandbox.window(sandbox.dir / "A")
            self.assertTrue(pump(lambda: w._path == first))
            w.player.pause()                         # the pretend sound card is fast: it would be at the next song soon
            self.assertTrue(w._art.own)
            w.resize(1100, 820)
            pump(seconds=0.5)
            seen = w.grab().toImage()

            def red(x: float, y: float) -> int:
                color = seen.pixelColor(round(x * seen.width() / w.width()), round(y * seen.height() / w.height()))
                return color.red() - color.blue()
            at = QtCore.QPointF(w.ring.mapTo(w, QtCore.QPoint(0, 0))) + w.ring.center
            inside, around, below = (red(at.x() + x, y) for x, y in (
                (0, at.y()), (w.ring.outer + 20, at.y()), (w.ring.outer + 20, w.height() - 8)))
            self.assertGreater(inside, around + 40, "a lens")
            self.assertGreater(around, below + 40, "gone behind the buttons")
            w._play_at(1)
            self.assertTrue(pump(lambda: w._path != first))
            self.assertIsNone(w._art, "the song without one shows the snail")

    def test_words_on_it_are_easy_to_read(self):
        """Even on an all white cover in the dark, or an all black one in the light."""
        app()
        size, at, radius = QtCore.QSize(1000, 800), QtCore.QPointF(626, 243), 160.0
        for light, color in ((False, "#ffffff"), (True, "#000000")):
            image = QtGui.QImage(400, 400, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor(color))
            for theme in included():
                c = theme.palette(light)
                for own, reading in ((True, False), (False, False), (True, True), (False, True)):
                    done = art.paint(size, 1.0, at, radius, 252, art.Art(image, own), c, reading, 44).toImage()
                    for x, y, key, least in ((626, 440, "text", 7.0), (626, 500, "muted", 4.5), (400, 700, "muted", 4.5),
                                             (100, 60, "muted", 4.5), (300, 22, "muted", 3.0),
                                             *([(626, 243, "text", 7.0)] if reading else [])):
                        px = done.pixelColor(x, y)
                        for below in (rgb(c["canvas_top"]), rgb(c["canvas_low"])):
                            on = tuple(o * (1 - px.alphaF()) + t * px.alphaF() for o, t in zip(below, px.getRgbF()[:3]))
                            self.assertGreaterEqual(contrast(rgb(c[key]), on), least,
                                                    f"{theme.name} light={light} own={own} reading={reading} {key} at {x},{y}")


class FolderTest(unittest.TestCase):
    def test_a_song_keeps_its_picture_and_sees_them_all(self):
        names = [f"p{i}.jpg" for i in range(12)]
        self.assertEqual(sorted(art.picture_for("a.mp3", t, names) for t in range(12)), list(range(12)))
        self.assertEqual(art.picture_for("a.mp3", 0, names), art.picture_for("a.mp3", 12, names))
        self.assertEqual(art.picture_for("a.mp3", 0, []), -1)
        songs = [f"{i}.mp3" for i in range(200)]
        moved = sum(names[art.picture_for(s, 0, names)] != (names + ["new.jpg"])[art.picture_for(s, 0, names + ["new.jpg"])]
                    for s in songs)
        self.assertLess(moved, 40, "a new picture changes few songs")

    def test_pictures_for_songs_without_a_cover(self):
        with Sandbox() as sandbox:
            pictures = sandbox.dir / "Pictures"
            (pictures / "more").mkdir(parents=True)
            (pictures / "broken.jpg").write_bytes(b"no picture")
            (pictures / "more" / "blue.png").write_bytes(picture("#2030ff"))
            (pictures / "notes.txt").write_text("x")
            self.assertEqual([Path(p).name for p in art.pictures(str(pictures))], ["broken.jpg", "blue.png"])
            settings.put("art/folder", str(pictures))
            path = song(sandbox.dir / "A" / "1.mp3", 3, 44100)
            w = sandbox.window(path)
            self.assertTrue(pump(lambda: w._art is not None))
            self.assertFalse(w._art.own)
            self.assertEqual(w._art.image.pixelColor(5, 5).name(), "#2030ff", "the broken one is left out")
            settings.put("art/folder", "")
            w._pictures_changed()
            self.assertIsNone(w._art)


if __name__ == "__main__":
    unittest.main()
