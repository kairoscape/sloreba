"""Covers inside song files: found in every kind of tag, never a reason to fail, and easy to read text on."""

from __future__ import annotations

import base64
import struct
import unittest
from unittest import mock

import numpy as np
from PySide6 import QtCore, QtGui

from src import cover
from src.themes import contrast, included

from .fakes import Sandbox, app, pump, song
from .test_themes import over, rgb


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
            self.assertIsNotNone(w.card._cover)
            w.resize(1100, 820)
            pump(seconds=0.1)

            def red(x: float) -> int:
                pixel = w.card.grab().toImage()
                color = pixel.pixelColor(round(pixel.width() * x), round(pixel.height() * 0.06))
                return color.red() - color.blue()
            self.assertGreater(red(0.93), red(0.1) + 25, "seen at the right, gone at the left")
            self.assertTrue(w.card.grab().toImage().hasAlphaChannel())
            w._play_at(1)
            self.assertTrue(pump(lambda: w._path != first))
            self.assertIsNone(w.card._cover, "the song without one shows the theme alone")

    def test_text_on_it_is_easy_to_read(self):
        """Even on an all white cover in the dark, or an all black one in the light."""
        app()
        for light, color in ((False, "#ffffff"), (True, "#000000")):
            image = QtGui.QImage(400, 400, QtGui.QImage.Format.Format_RGB32)
            image.fill(QtGui.QColor(color))
            for theme in included():
                c = theme.palette(light)
                done = cover.faded(image, 2.6, light).convertToFormat(QtGui.QImage.Format.Format_RGBA8888)
                a = np.frombuffer(done.constBits(), np.uint8).reshape(done.height(), done.width(), 4) / 255
                for below in (rgb(c["canvas_top"]), rgb(c["canvas_low"])):
                    card = over(c["hero_low"], over(c["canvas_low"], below, c["tint"]))
                    for x, y, key, least in ((0.02, 0.2, "muted", 4.5), (0.3, 0.12, "text", 7.0), (0.6, 0.12, "text", 4.5),
                                             (0.97, 0.67, "muted", 3.0), (0.97, 0.85, "muted", 3.0)):
                        r, g, b, alpha = a[round(y * done.height()), round(x * done.width())]
                        on = tuple(o * (1 - alpha) + t * alpha for o, t in zip(card, (r, g, b)))
                        got = contrast(rgb(c[key]), on)
                        self.assertGreaterEqual(got, least, f"{theme.name} light={light} {key} at {x},{y}")


if __name__ == "__main__":
    unittest.main()
