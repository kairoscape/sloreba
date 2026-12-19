"""Where songs are saved and where the song list looks. Uses made-up paths, no real folders."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src.audio_io import default_save_dir, is_synced, search_dirs

HOME = Path.home()
ONEDRIVE = HOME / "OneDrive"


class SaveFolderTest(unittest.TestCase):
    def test_music_in_onedrive_saves_locally_instead(self):
        got = default_save_dir(ONEDRIVE / "Music", roots=[ONEDRIVE])
        self.assertEqual(got, HOME / "Music" / "Slowverb")
        self.assertFalse(is_synced(got, [ONEDRIVE]))

    def test_local_music_saves_in_music(self):
        music = Path(os.path.abspath("/data/Music"))
        self.assertEqual(default_save_dir(music, roots=[ONEDRIVE]), music / "Slowverb")

    def test_synced_only_inside_the_cloud_folder(self):
        self.assertTrue(is_synced(ONEDRIVE / "Music" / "Slowverb", [ONEDRIVE]))
        self.assertFalse(is_synced(HOME / "OneDriveStuff" / "x", [ONEDRIVE]))   # name prefix only
        self.assertFalse(is_synced(HOME / "Music", []))

    def test_setting_is_remembered(self):
        from PySide6.QtCore import QSettings

        from src import settings

        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, tmp)
            settings.set_save_dir(Path(tmp) / "Slowverb")
            self.assertEqual(settings.save_dir(), Path(tmp) / "Slowverb")
            settings.set_save_dir(Path(tmp) / "gone-drive" / "nested" / "Slowverb")   # parent missing
            self.assertEqual(settings.save_dir(), default_save_dir())


class SongListTest(unittest.TestCase):
    def test_adds_the_folder_around_the_save_folder(self):
        media = Path(os.path.abspath("/media/Music"))
        self.assertIn(media, search_dirs(media / "Slowverb"))

    def test_never_a_whole_drive_or_home(self):
        root = Path(os.path.abspath("/"))
        self.assertNotIn(root, search_dirs(root / "Slowverb"))
        self.assertNotIn(HOME, search_dirs(HOME / "Slowverb"))

    def test_no_folder_twice(self):
        dirs = search_dirs(search_dirs()[0] / "Slowverb")       # save folder inside Music
        self.assertEqual(len(dirs), len(set(dirs)))


if __name__ == "__main__":
    unittest.main()
