"""The player on its own, calling the sound card's callback by hand."""

from __future__ import annotations

import contextlib
import io
import sys
import time
import unittest
from unittest import mock

import numpy as np

from src import player as player_module
from src.audio_io import render
from src.dsp import PRESETS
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

    def hear(self, p, most=400):
        """Everything it plays, until the song is over."""
        out, heard = np.zeros((BLOCK, 2), np.float32), []
        while not p.ended and len(heard) < most:
            self.filled(lambda q: len(q) > 0)
            p._callback(out, BLOCK, None, None)
            heard.append(out.copy())
        return np.concatenate(heard)

    def test_the_reverb_rings_out_like_in_the_saved_file(self):
        noise = np.random.default_rng(1).uniform(-0.3, 0.3, (2, 44100)).astype(np.float32)
        for name in ("Slowed + Reverb", "Nightcore"):
            with self.subTest(name):
                p = self.player
                p.set_params(PRESETS[name])
                p.load(noise, 44100)
                p.play()
                heard = self.hear(p)
                self.assertTrue(p.ended)
                saved = render(noise, 44100, PRESETS[name])
                self.assertAlmostEqual(len(heard) / 44100, saved.shape[1] / 44100, delta=0.15)
                self.assertLess(np.abs(heard[-200:]).max(), 0.01 if PRESETS[name].reverb else 1)

    def test_a_jump_while_the_reverb_rings_goes_back_into_the_song(self):
        p = self.player
        p.set_params(PRESETS["Slowed + Reverb"])
        noise = np.random.default_rng(1).uniform(-0.3, 0.3, (2, 44100)).astype(np.float32)
        for paused in (False, True):
            p.load(noise, 44100)
            p.play()
            out = np.zeros((BLOCK, 2), np.float32)
            while p._ringing is None:
                self.filled(lambda q: len(q) > 0)
                p._callback(out, BLOCK, None, None)
            if paused:
                p.pause()
            p.seek(0.1)
            p.play()
            self.assertGreater(len(self.hear(p)), 44100 * 0.9)

    def test_a_jump_right_after_the_end_goes_on_playing(self):
        p = self.player
        p.load(np.zeros((2, 44100), np.float32), 44100)
        p.play()
        self.hear(p)
        self.assertFalse(p.is_playing)
        p.seek(0.5)
        self.assertTrue(p.is_playing)
        p.play()                                             # at once, before the jump was made
        self.filled(lambda q: len(q) > 2)
        self.assertGreater(p._queue[-1][1] / 44100, 0.5)
        p.pause()                                            # but a song that stopped stays stopped
        p.seek(0.2)
        self.assertFalse(p.is_playing)

    def test_one_bad_moment_does_not_end_the_music(self):
        p, real, left = self.player, Player._render, [1]

        def fails(reader, *more):
            if reader.position > 44100 and left[0]:
                left[0] -= 1
                raise ValueError("something odd")
            return real(reader, *more)
        out = np.zeros((BLOCK, 2), np.float32)
        with mock.patch.object(Player, "_render", staticmethod(fails)), contextlib.redirect_stderr(io.StringIO()):
            p.load(np.zeros((2, 44100 * 5), np.float32), 44100)
            p.play()
            for _ in range(80):
                self.filled(lambda q: len(q) > 0)
                p._callback(out, BLOCK, None, None)
            self.assertAlmostEqual(p.position_seconds, 80 * BLOCK / 44100, delta=0.05)       # nothing left out
            self.assertFalse(p.broken)
            left[0] = 1000                                    # every time: stop, say so, and stay alive
            p.seek(0.5)
            end = time.monotonic() + 5
            while not p.broken and time.monotonic() < end:
                time.sleep(0.005)
            self.assertTrue(p.broken)
            self.assertFalse(p.is_playing)
            left[0] = 0
            p.play()
            p._queue.clear()
            self.filled()

    def test_works_further_ahead_on_a_computer_that_is_too_busy(self):
        p = self.player
        p.load(np.zeros((2, 44100 * 60), np.float32), 44100)
        p.play()
        out = np.zeros((BLOCK, 2), np.float32)
        p._callback(out, BLOCK, None, None)                   # nothing was ready yet: not a gap
        start = p._ahead
        self.filled()
        for _ in range(start):
            p._callback(out, BLOCK, None, None)
        with p._cond:                                         # held up
            for _ in range(20):
                p._callback(out, BLOCK, None, None)
        self.assertEqual((start, p._ahead), (player_module.AHEAD, player_module.AHEAD + 2))
        self.filled(lambda q: len(q) == player_module.AHEAD + 2)

    def test_starts_part_way(self):
        p = self.player
        p.load(np.zeros((2, 44100 * 60), np.float32), 44100, at=30)
        self.assertEqual((p.position_seconds, p.is_playing), (30, False))
        p.play()
        self.filled()
        p._callback(np.zeros((BLOCK, 2), np.float32), BLOCK, None, None)
        self.assertAlmostEqual(p.position_seconds, 30, delta=0.1)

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
