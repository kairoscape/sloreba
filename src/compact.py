"""A song kept in half the memory: 16 bits a sample instead of 32.

Every stretch of 4096 frames has its own scale, always a power of two. So a CD, an MP3 or anything else made
from 16-bit sound comes back exactly as it was where the file was 16-bit, and otherwise with an error at least
90 dB below the loudest point of that same tenth of a second, in quiet passages too. Files with more than
16 bits are not packed at all (see audio_io.load_audio).
"""

from __future__ import annotations

import numpy as np

STEP = 4096
_AT_ONCE = 64 * STEP                          # packed piece by piece, so that packing needs little room


def _whole(piece: np.ndarray, scale: np.ndarray) -> np.ndarray:
    """The samples as whole numbers, each stretch by its own scale. Broken samples become silence."""
    by = np.repeat(32768 / scale, STEP)[:piece.shape[1]].astype(np.float32)
    return np.nan_to_num(np.rint(piece * by), nan=0.0)


class Compact:
    """Looks enough like the (2, frames) float array it was made from: shape, and part() to read from it."""

    def __init__(self, audio: np.ndarray) -> None:
        self.shape = audio.shape
        channels, n = audio.shape
        self._data = np.empty(audio.shape, np.int16)
        self._scale = np.ones(-(-n // STEP), np.float32)
        for a in range(0, n, _AT_ONCE):
            piece = audio[:, a:a + _AT_ONCE]
            edges = np.arange(0, piece.shape[1], STEP)
            # fmax and fmin: a broken sample (not a number) says nothing about how loud the rest is.
            peak = np.fmax(np.fmax.reduceat(piece, edges, axis=1).max(axis=0),
                           -np.fmin.reduceat(piece, edges, axis=1).min(axis=0))
            peak = np.nan_to_num(peak, nan=1.0, posinf=1.0)
            scale = np.exp2(np.ceil(np.log2(np.maximum(peak, 2.0 ** -40))))      # peak / scale is 0.5 to 1
            whole = _whole(piece, scale)
            # Exactly +1.0 has no 16-bit number (-1.0 has): that stretch takes the next scale.
            tight = np.maximum.reduceat(whole, edges, axis=1).max(axis=0) > 32767
            if tight.any():
                scale[tight] *= 2
                whole = _whole(piece, scale)
            self._data[:, a:a + _AT_ONCE] = whole.clip(-32768, 32767)
            self._scale[a // STEP:a // STEP + len(scale)] = scale / 32768

    @property
    def nbytes(self) -> int:
        return self._data.nbytes + self._scale.nbytes

    def part(self, start: int, end: int) -> np.ndarray:
        """Frames start..end as float32, like audio[:, start:end]."""
        start, end = max(start, 0), min(end, self.shape[1])
        out = self._data[:, start:max(end, start)].astype(np.float32)
        for block in range(start // STEP, -(-end // STEP) if end > start else 0):
            a = max(block * STEP - start, 0)
            out[:, a:(block + 1) * STEP - start] *= self._scale[block]
        return out


def part(audio, start: int, end: int) -> np.ndarray:
    """The same for a song that is a plain array."""
    return audio[:, start:end] if isinstance(audio, np.ndarray) else audio.part(start, end)
