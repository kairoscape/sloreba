"""A small binding to the Rubber Band Library's C interface (rubberband-c.h), using ctypes.

Only what live stretching needs. The library itself is a separate file:
  * the packaged app carries it in lib/;
  * from source, tools/build_rubberband.py builds it into lib/;
  * on Linux the distribution's own librubberband (3.0 or newer) works too.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
from ctypes import POINTER, c_double, c_float, c_int, c_uint, c_void_p
from pathlib import Path

import numpy as np

# RubberBandOption values from rubberband-c.h
PROCESS_REALTIME = 0x00000001
PITCH_HIGH_CONSISTENCY = 0x04000000
CHANNELS_TOGETHER = 0x10000000
ENGINE_FINER = 0x20000000

LIB_NAME = {"win32": "rubberband.dll", "darwin": "librubberband.dylib"}.get(sys.platform, "librubberband.so")
_Channels = POINTER(POINTER(c_float))


def _candidates() -> list[str]:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    found = [str(root / "lib" / LIB_NAME)]
    if sys.platform != "win32" and not hasattr(sys, "_MEIPASS"):
        system = ctypes.util.find_library("rubberband")
        if system:
            found.append(system)
    return found


def _load() -> ctypes.CDLL:
    for name in _candidates():
        if os.path.isabs(name) and not os.path.exists(name):
            continue
        try:
            lib = ctypes.CDLL(name)
            lib.rubberband_get_engine_version             # 3.0+: has the "finer" engine
        except (OSError, AttributeError):
            continue
        for fn, res, args in (
            ("new", c_void_p, (c_uint, c_uint, c_int, c_double, c_double)),
            ("delete", None, (c_void_p,)),
            ("set_time_ratio", None, (c_void_p, c_double)),
            ("set_pitch_scale", None, (c_void_p, c_double)),
            ("get_preferred_start_pad", c_uint, (c_void_p,)),
            ("get_start_delay", c_uint, (c_void_p,)),
            ("get_samples_required", c_uint, (c_void_p,)),
            ("process", None, (c_void_p, _Channels, c_uint, c_int)),
            ("available", c_int, (c_void_p,)),
            ("retrieve", c_uint, (c_void_p, _Channels, c_uint)),
        ):
            f = getattr(lib, f"rubberband_{fn}")
            f.restype, f.argtypes = res, args
        return lib
    raise RuntimeError(
        "The Rubber Band library is missing. Build it with: python tools/build_rubberband.py"
        + ("" if sys.platform == "win32" else " (or install your system's librubberband 3 package)"))


_lib: ctypes.CDLL | None = None


def _pointers(a: np.ndarray):
    """float** for a C-contiguous float32 (channels, frames) array. `a` must outlive the call."""
    rows = (POINTER(c_float) * a.shape[0])()
    base, stride = a.ctypes.data, a.strides[0]
    for i in range(a.shape[0]):
        rows[i] = ctypes.cast(base + i * stride, POINTER(c_float))
    return rows


class Stretcher:
    """Real-time time-stretch and pitch-shift. Audio is float32, shaped (channels, frames)."""

    def __init__(self, sample_rate: int, channels: int, options: int) -> None:
        global _lib
        self._state = None
        if _lib is None:
            _lib = _load()
        self._channels = channels
        self._state = _lib.rubberband_new(sample_rate, channels, options, 1.0, 1.0)
        if not self._state:
            raise RuntimeError("Rubber Band could not start.")

    def __del__(self) -> None:
        if self._state and _lib is not None:
            _lib.rubberband_delete(self._state)
            self._state = None

    def set_time_ratio(self, ratio: float) -> None:
        _lib.rubberband_set_time_ratio(self._state, ratio)

    def set_pitch_scale(self, scale: float) -> None:
        _lib.rubberband_set_pitch_scale(self._state, scale)

    def preferred_start_pad(self) -> int:
        return _lib.rubberband_get_preferred_start_pad(self._state)

    def start_delay(self) -> int:
        return _lib.rubberband_get_start_delay(self._state)

    def samples_required(self) -> int:
        return _lib.rubberband_get_samples_required(self._state)

    def available(self) -> int:
        """Frames ready to retrieve; -1 once everything has been processed and retrieved."""
        return _lib.rubberband_available(self._state)

    def process(self, audio: np.ndarray, final: bool = False) -> None:
        audio = np.ascontiguousarray(audio, dtype=np.float32)
        if audio.ndim != 2 or audio.shape[0] != self._channels:
            raise ValueError(f"expected ({self._channels}, frames) audio, got {audio.shape}")
        _lib.rubberband_process(self._state, _pointers(audio), audio.shape[1], int(final))

    def retrieve(self, frames: int) -> np.ndarray:
        out = np.zeros((self._channels, max(0, frames)), np.float32)
        got = _lib.rubberband_retrieve(self._state, _pointers(out), out.shape[1]) if frames > 0 else 0
        return out[:, :got]
