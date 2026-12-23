"""Opening and saving files: channels, rates, broken files, tags, and where ffmpeg may come from."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from mutagen import File as TagFile

from src import audio_io
from src.audio_io import SongError, clean_leftovers, export_name, folder_songs, load_audio, save_mp3
from src.dsp import Params

from .fakes import Sandbox, song


class FilesTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_mono_surround_and_high_rates(self):
        mono, sr = load_audio(song(self.dir / "m.wav", channels=1))
        self.assertEqual((mono.shape[0], sr), (2, 22050))
        hi, sr = load_audio(song(self.dir / "hi.wav", 0.5, sr=96000))
        self.assertEqual(sr, 48000)
        self.assertAlmostEqual(hi.shape[1], 24000, delta=100)
        centre = np.zeros((6, 1000), np.float32)
        centre[2] = 0.5                                     # vocals sit here
        out, _ = audio_io._fit(centre, 44100)
        self.assertGreater(out.max(), 0.3)

    def test_plain_words_for_broken_and_missing(self):
        (self.dir / "x.mp3").write_bytes(b"nope" * 100)
        with self.assertRaisesRegex(SongError, "damaged"):
            load_audio(str(self.dir / "x.mp3"))
        with self.assertRaisesRegex(SongError, "right now"):
            load_audio(str(self.dir / "gone.mp3"))
        (self.dir / "x.m4a").write_bytes(b"nope")
        with mock.patch.object(audio_io, "can_decode_everything", lambda: False):
            with self.assertRaisesRegex(SongError, "ffmpeg"):
                load_audio(str(self.dir / "x.m4a"))

    def test_a_song_collected_piece_by_piece(self):
        rng = np.random.default_rng(0)
        pieces = [rng.standard_normal((2, int(n)), np.float32) for n in rng.integers(1, 30000, 12)]
        whole = np.concatenate(pieces, axis=1)
        n = whole.shape[1]
        for room in (0, 100, n - 1, n, n + 50, 5 * n):       # what the file says can be wrong
            growing = audio_io._Growing(room)
            for piece in pieces:
                growing.add(piece)
            got = growing.done()
            self.assertTrue(np.array_equal(got, whole), room)
            self.assertTrue(got.flags.c_contiguous)
            held = got if got.base is None else got.base
            self.assertLess(held.nbytes, 1.2 * whole.nbytes, room)

    @unittest.skipUnless(audio_io.can_decode_everything(), "needs PyAV or ffmpeg")
    def test_m4a(self):
        path = self.dir / "a.m4a"
        self._encode(path, "aac")
        audio, sr = load_audio(str(path))
        self.assertAlmostEqual(audio.shape[1] / sr, 2.0, delta=0.15)
        self.assertGreater(np.abs(audio).max(), 0.1)

    def _encode(self, path: Path, codec: str) -> None:
        try:
            import av
        except ImportError:
            import subprocess

            subprocess.run([audio_io._find_ffmpeg(), "-v", "error", "-f", "lavfi", "-i",
                            "sine=frequency=330:duration=2,volume=3", "-c:a", codec, str(path)], check=True)
            return
        t = np.arange(88200) / 44100
        x = np.stack([0.3 * np.sin(2 * np.pi * 330 * t)] * 2).astype(np.float32)
        with av.open(str(path), "w") as c:
            s = c.add_stream(codec, rate=44100, layout="stereo")
            for i in range(0, x.shape[1], 1024):
                f = av.AudioFrame.from_ndarray(np.ascontiguousarray(x[:, i:i + 1024]), format="fltp", layout="stereo")
                f.sample_rate, f.pts = 44100, i
                c.mux(s.encode(f))
            c.mux(s.encode(None))

    @unittest.skipUnless(audio_io.can_decode_everything(), "needs PyAV or ffmpeg")
    def test_damaged_spot_does_not_cost_the_song(self):
        path = self.dir / "a.m4a"
        self._encode(path, "aac")
        data = bytearray(path.read_bytes())
        at = data.index(b"mdat") + 4 + 6000
        data[at:at + 200] = bytes(range(200))
        path.write_bytes(data)
        audio, sr = load_audio(str(path))
        self.assertGreater(audio.shape[1] / sr, 1.2)

    @unittest.skipUnless(audio_io.can_decode_everything(), "needs PyAV or ffmpeg")
    def test_mp3_that_does_not_say_how_long_it_is(self):
        path = self.dir / "v.mp3"
        t = np.arange(44100 * 12) / 44100
        x = np.stack([0.5 * np.sin(2 * np.pi * 330 * t) * (t > 6)] * 2).astype(np.float32)     # quiet, then loud
        with audio_io.AudioFile(str(path), "w", samplerate=44100, num_channels=2, quality="V5") as f:
            f.write(x)
        data = path.read_bytes()
        info = max(data.find(b"Xing"), data.find(b"Info"))
        if info >= 0:                                        # break the header with the length
            path.write_bytes(data[:info] + bytes(120) + data[info + 120:])
        audio, sr = load_audio(str(path))
        self.assertAlmostEqual(audio.shape[1] / sr, 12, delta=0.3)

    def test_vorbis_surround_channels(self):
        path = str(self.dir / "s.ogg")
        song(Path(path), 0.2)
        vorbis = np.zeros((6, 4410), np.float32)
        vorbis[1] = 0.5                                      # Vorbis keeps the centre second

        class Fake:
            frames, samplerate, exact_duration_known = 4410, 44100, True
            __enter__ = lambda self: self                    # noqa: E731
            __exit__ = lambda self, *a: None                 # noqa: E731
            read = lambda self, n: vorbis                    # noqa: E731
        with mock.patch.object(audio_io, "AudioFile", lambda p: Fake()):
            out, _ = load_audio(path)
        self.assertAlmostEqual(float(out[0, 0]), float(out[1, 0]), places=5)
        self.assertGreater(float(out[0, 0]), 0.3)

    def test_saving_where_it_is_not_allowed(self):
        x = np.zeros((2, 4410), np.float32)
        with mock.patch("builtins.open", side_effect=PermissionError(13, "no")):
            with self.assertRaisesRegex(SongError, "another folder"):
                save_mp3(x, 44100, self.dir / "x.mp3")
        self.assertTrue(save_mp3(x, 37800, self.dir / "odd.mp3"))

    def test_ffmpeg_never_from_the_current_folder(self):
        name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        (self.dir / name).write_bytes(b"")
        os.chmod(self.dir / name, 0o755)
        old = os.getcwd()
        os.chdir(self.dir)
        try:
            with mock.patch.dict(os.environ, {"PATH": os.pathsep.join([".", "", str(self.dir)])}):
                self.assertIsNone(audio_io._find_ffmpeg())
        finally:
            os.chdir(old)

    def test_saved_song_has_tags_and_cancel_leaves_nothing(self):
        x = np.zeros((2, 44100), np.float32)
        out = self.dir / "new" / "Song (0.85x).mp3"
        self.assertTrue(save_mp3(x, 44100, out, out.stem, "Someone"))
        tags = TagFile(str(out), easy=True)
        self.assertEqual((tags["title"], tags["artist"]), (["Song (0.85x)"], ["Someone"]))
        self.assertFalse(save_mp3(x, 44100, self.dir / "c.mp3", cancelled=lambda: True))
        self.assertEqual([p.name for p in self.dir.glob("*.mp3")] + [p.name for p in self.dir.glob(".*")], [])

    def test_leftovers_are_cleaned_but_nothing_else(self):
        for n in (".a.part.mp3", "b.mp3", ".hidden.mp3"):
            (self.dir / n).write_bytes(b"x")
            os.utime(self.dir / n, (1, 1))
        clean_leftovers(self.dir)
        self.assertEqual(sorted(p.name for p in self.dir.iterdir()), [".hidden.mp3", "b.mp3"])

    def test_odd_names(self):
        name = export_name("a\x07b/c" + "\u97f3" * 200, Params(speed=0.85))
        self.assertLess(len(name.encode()), 230)
        self.assertNotRegex(name, r"[\x00-\x1f/]")
        song(self.dir / "track\u00b2.wav", 0.1)              # a superscript 2 is not a number
        self.assertEqual(len(folder_songs(self.dir)), 1)


class SettingsTest(unittest.TestCase):
    def test_simple_values_and_old_name(self):
        from src import settings

        with Sandbox():
            self.assertEqual(settings.get("play/repeat"), "off")
            settings.put("play/shuffle", True)
            settings.put("play/volume", 0.4)
            self.assertEqual((settings.get("play/shuffle"), settings.get("play/volume")), (True, 0.4))
            settings.put("window/mini_position", "-120,40")
            self.assertEqual(settings.pair("window/mini_position"), (-120, 40))
            for text, good in (("nan", 1.0), ("abc", 1.0), ("", 1.0), ("7", 1.0), ("0.5", 0.5)):
                settings._store().setValue("play/volume", text)
                settings._cache.clear()
                self.assertEqual(settings.get("play/volume"), good, text)
            broken = settings.sound_from_text('{"speed": 0, "pitch": 99999, "reverb": NaN, "bass": 1e999}')
            self.assertEqual((broken.speed, broken.pitch, broken.reverb, broken.bass), (0.5, 12.0, 0.0, 0.0))
            settings.put("window/size", "huge")
            self.assertIsNone(settings.pair("window/size"))
            settings._store().clear()
            settings._cache.clear()
            old = settings._store("Slowverb")
            old.setValue("look/theme", "light")
            old.sync()
            settings.adopt_old_settings()
            self.assertEqual(settings.theme_name(), "light")


if __name__ == "__main__":
    unittest.main()
