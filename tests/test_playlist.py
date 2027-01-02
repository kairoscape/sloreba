"""Playing a folder: track order, and the sound carried from song to song and between runs."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.audio_io import folder_songs
from src.dsp import PRESETS, Moment, Params


class FolderSongsTest(unittest.TestCase):
    def test_track_order_numbers_subfolders_and_skips(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("10 Ten.mp3", "2 two.flac", "1 One.MP3", "cover.jpg", ".hidden.mp3",
                         "CD2/1 Later.mp3", "CD1/1 First.wav", ".cache/x.mp3"):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b"")
            names = [Path(p).relative_to(root).as_posix() for p in folder_songs(root)]
        self.assertEqual(names, ["1 One.MP3", "2 two.flac", "10 Ten.mp3", "CD1/1 First.wav", "CD2/1 Later.mp3"])

    def test_empty_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(folder_songs(tmp), [])


class SoundMemoryTest(unittest.TestCase):
    def test_round_trip_leaves_out_moments(self):
        from src.settings import sound_from_text, sound_to_text

        p = Params(speed=0.8, pitch=-2, keep_pitch=False, reverb=0.6, bass=0.4, eightd=True,
                   moments=(Moment("underwater", 1, 5, 0.5),))
        back = sound_from_text(sound_to_text(p))
        self.assertEqual(back, Params(speed=0.8, pitch=-2.0, keep_pitch=False, reverb=0.6, bass=0.4,
                                      eightd=True))

    def test_broken_or_old_settings_fall_back_to_defaults(self):
        from src.settings import sound_from_text

        self.assertEqual(sound_from_text("not json"), Params())
        self.assertEqual(sound_from_text('{"speed": "fast", "volume": 3}'), Params())
        self.assertEqual(sound_from_text('{"reverb": 1}').reverb, 1.0)          # int is fine
        self.assertEqual(sound_from_text('{"keep_pitch": 0.5}').keep_pitch, True)  # wrong type ignored

    def test_remembered_between_runs(self):
        from PySide6.QtCore import QSettings

        from src import settings

        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp)
            self.assertEqual(settings.last_sound(), PRESETS["Slowed + Reverb"], "the first time")
            self.assertEqual(settings.last_sound(), PRESETS["Slowed + Reverb"], "and the next, if it was left so")
            settings.set_last_sound(Params(speed=0.85, reverb=0.5))
            self.assertEqual(settings.last_sound(), Params(speed=0.85, reverb=0.5))

    def test_an_update_leaves_the_sound_alone(self):
        from PySide6.QtCore import QSettings

        from src import settings

        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp)
            settings.set_last_folder(tmp)                    # used before, and the sound never touched
            self.assertEqual(settings.last_sound(), Params())


if __name__ == "__main__":
    unittest.main()
