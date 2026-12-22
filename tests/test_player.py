"""The player on its own, calling the sound card's callback by hand."""

from __future__ import annotations

import contextlib
import io
import sys
import time
import unittest
from unittest import mock

import numpy as np

from src.player import BLOCK, Player, _refresh_devices as REFRESH

from .fakes import Sandbox


class PlayerTest(unittest.TestCase):
    def setUp(self) -> None:
        box = Sandbox().__enter__()
        self.addCleanup(box.__exit__, None, None, None)
        self.player = Player()
        self.addCleanup(self.player.close)
        self.player._ensure_stream = lambda sr: True        # no sound card thread: pulled by hand here

    def filled(self, until=lambda q: len(q) >= 4) -> None:
        end = time.monotonic() + 5
        while not until(self.player._queue) and time.monotonic() < end:
            time.sleep(0.005)
        self.assertTrue(until(self.player._queue))

    def test_jumping_back_at_the_very_end_does_not_end_the_song(self):
        p = self.player
        p.load(np.zeros((2, 44100), np.float32), 44100)
        p.seek(0.97)
        p.play()
        self.filled(lambda q: len(q) and q[-1][2])           # the last block is waiting to be played
        p.seek(0.2)
        out = np.zeros((BLOCK, 2), np.float32)
        for _ in range(8):
            self.filled(lambda q: len(q) > 0)
            p._callback(out, BLOCK, None, None)
        self.assertFalse(p.ended)
        self.assertTrue(p.is_playing)
        self.assertAlmostEqual(p.fraction, 0.3, delta=0.15)

    def test_holding_an_arrow_key_moves_all_the_way(self):
        p = self.player
        p.load(np.zeros((2, 44100 * 60), np.float32), 44100)
        p.play()
        out = np.zeros((BLOCK, 2), np.float32)
        for _ in range(5):
            self.filled(lambda q: len(q) > 0)
            p.seek((p.position_seconds + 5) / p.source_seconds)
            p._callback(out, BLOCK, None, None)
        self.assertGreater(p.position_seconds, 24.9)

    def test_sound_comes_back_after_the_sound_service_restarts(self):
        class Fake:
            class PortAudioError(Exception):
                pass

            up, broken = True, True

            def _terminate(self):
                if not self.up:
                    raise self.PortAudioError("not initialized")
                self.up = False

            def _initialize(self):
                if self.broken:
                    raise self.PortAudioError("service restarting")
                self.up = True

        fake = Fake()
        with mock.patch.dict(sys.modules, {"sounddevice": fake}), contextlib.redirect_stderr(io.StringIO()):
            REFRESH()
            self.assertFalse(fake.up)
            fake.broken = False
            REFRESH()
        self.assertTrue(fake.up)


if __name__ == "__main__":
    unittest.main()
