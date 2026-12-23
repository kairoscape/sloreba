"""Speed + pitch, streamed: source audio in, slowed/sped-up audio out, block by block.

Two ways to change speed, picked by the "Keep original pitch" switch:

* keep_pitch=True  -> Rubber Band (R3 "finer" engine, real-time mode) time-stretches, so the
  key stays the same. Ratios can change while it runs, so the speed slider is live.
* keep_pitch=False -> tape/vinyl style: the source is simply read faster or slower through a
  windowed-sinc resampler. Pitch follows speed and there are no stretching artifacts at all.

An extra pitch shift (semitones) goes through Rubber Band in either mode. At speed 1 / pitch 0
the source is passed through untouched.
"""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from . import rubberband as rb_lib
from .compact import part
from .dsp import Params

_RB_OPTIONS = (
    rb_lib.PROCESS_REALTIME
    | rb_lib.ENGINE_FINER
    | rb_lib.CHANNELS_TOGETHER
    | rb_lib.PITCH_HIGH_CONSISTENCY
)
_SINC_HALF_TAPS = 16
_SINC_PHASES = 512


@lru_cache(maxsize=4)
def _sinc_table(rate: float) -> np.ndarray:
    """The low-pass at each 1/512 of a sample. In between it is interpolated: the error is below -110 dB."""
    cutoff = 0.97 / rate                              # anti-alias when reading faster
    half = math.ceil(_SINC_HALF_TAPS / cutoff)
    x = np.arange(-half + 1, half + 1) - np.arange(_SINC_PHASES + 1)[:, None] / _SINC_PHASES
    win = 0.42 + 0.5 * np.cos(np.pi * x / half) + 0.08 * np.cos(2 * np.pi * x / half)
    kern = np.sinc(cutoff * x) * win
    return (kern / kern.sum(axis=1, keepdims=True)).astype(np.float32)


def song_times(start: float, end: float, n: int, sr: int) -> np.ndarray:
    """Song time (seconds) of each of n output samples that covered source frames start..end."""
    return (start + (end - start) * np.arange(n) / n) / sr


def topology(p: Params) -> tuple[bool, bool]:
    """(resample?, rubber band?) — a reader must be rebuilt when this changes."""
    tape = not p.keep_pitch
    use_rb = (p.keep_pitch and abs(p.speed - 1) > 1e-4) or abs(p.pitch) > 1e-4
    return (tape and abs(p.speed - 1) > 1e-4, use_rb)


class Reader:
    """Pulls processed blocks from `audio`: (2, N) frames, as a float32 array or packed (compact.py).
    Positions are source frames."""

    def __init__(self, audio, sr: int, params: Params, start: float = 0.0) -> None:
        self.audio = audio
        self.sr = sr
        self.n = audio.shape[1]
        self.topology = topology(params)
        # Next source frame to read. A whole one: from in between, every frame would need resampling.
        self._read_pos = float(round(min(max(start, 0.0), self.n)))
        self.position = self._read_pos                         # source frame now coming out
        self.done = False
        self._src_done = False
        self._rate = 1.0
        self._speed = 1.0
        self._rb: rb_lib.Stretcher | None = None
        self._drop = 0
        if self.topology[1]:
            self._rb = rb_lib.Stretcher(sr, 2, _RB_OPTIONS)
        self.set_params(params)
        if self._rb is not None:
            pad = self._rb.preferred_start_pad()
            self._rb.process(np.zeros((2, pad), np.float32))
            self._drop = self._rb.start_delay()

    def set_params(self, p: Params) -> None:
        """Speed/pitch within the same topology. Call from the thread that calls pull()."""
        self._speed = p.speed
        self._rate = p.speed if self.topology[0] else 1.0
        if self._rb is not None:
            self._rb.set_time_ratio(1.0 / p.speed if p.keep_pitch else 1.0)
            self._rb.set_pitch_scale(2 ** (p.pitch / 12))

    # --- stage 1: read the source at `rate` -----------------------------------------------
    def _read(self, n: int) -> np.ndarray:
        pos, rate = self._read_pos, self._rate
        if rate == 1.0 and pos.is_integer():
            i = int(pos)
            out = part(self.audio, i, i + n)
            self._read_pos = float(min(i + n, self.n))
        else:
            avail = int((self.n - pos) / rate) if pos < self.n else 0
            n = max(0, min(n, avail))
            out = self._sinc(pos, rate, n)
            self._read_pos = min(pos + rate * n, float(self.n)) if n else float(self.n)
        if self._read_pos >= self.n:
            self._src_done = True
        return np.ascontiguousarray(out, dtype=np.float32)

    def _sinc(self, pos: float, rate: float, n: int) -> np.ndarray:
        if n == 0:
            return np.zeros((2, 0), np.float32)
        table = _sinc_table(max(rate, 1.0))
        half = table.shape[1] // 2
        t = pos + rate * np.arange(n)
        i0 = np.floor(t).astype(np.int64)
        at = (t - i0) * _SINC_PHASES
        row = at.astype(np.int64)
        lo = int(i0[0]) - half + 1
        hi = int(i0[-1]) + half + 1
        seg = part(self.audio, max(lo, 0), min(hi, self.n))
        seg = np.pad(seg, ((0, 0), (max(0, -lo), max(0, hi - self.n))))
        kern = table[row]                                  # (n, taps)
        kern += (table[row + 1] - kern) * (at - row).astype(np.float32)[:, None]
        near = sliding_window_view(seg, 2 * half, axis=1)[:, i0 - i0[0]]
        return np.einsum("cnt,nt->cn", near, kern)

    # --- stage 2: Rubber Band, then hand out blocks ----------------------------------------
    def pull(self, n: int) -> np.ndarray:
        """Next n output frames (zero-padded once the song has ended; then `done` is True)."""
        start_pos = self.position
        if self._rb is None:
            out = self._read(n)
            self.position = self._read_pos
            if self._src_done and out.shape[1] < n:
                self.done = True
        else:
            rb = self._rb
            while rb.available() < n + self._drop and not self._src_done:
                chunk = self._read(max(rb.samples_required(), 512))
                rb.process(chunk, final=self._src_done)
            if self._drop:
                take = min(self._drop, max(rb.available(), 0))
                if take:
                    rb.retrieve(take)
                self._drop -= take
            avail = max(rb.available(), 0)
            out = rb.retrieve(min(n, avail)) if avail else np.zeros((2, 0), np.float32)
            self.position = min(start_pos + out.shape[1] * self._speed, float(self.n))
            if self._src_done and out.shape[1] < n:
                self.done = True
                self.position = float(self.n)
        if out.shape[1] < n:
            out = np.pad(out, ((0, 0), (0, n - out.shape[1])))
        return out
