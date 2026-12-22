"""The filters' inner loop, in native code (native/biquads.cpp, built into lib/)."""

from __future__ import annotations

import ctypes
import sys
from ctypes import c_int, c_void_p
from pathlib import Path

import numpy as np

LIB_NAME = {"win32": "biquads.dll", "darwin": "libbiquads.dylib"}.get(sys.platform, "libbiquads.so")
_path = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent)) / "lib" / LIB_NAME
if not _path.exists():
    raise RuntimeError("Sloreba's filters are missing. Build them with: python tools/build_rubberband.py")
_run = ctypes.CDLL(str(_path)).sloreba_biquads
_run.restype, _run.argtypes = None, (c_void_p, c_int, c_void_p, c_int, c_int, c_void_p)


def sosfilt(sos: np.ndarray, x: np.ndarray, zi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Filter x (channels, frames). sos: rows of [b0 b1 b2 1 a1 a2]. zi: (channels, rows, 2),
    the state to go on from. Gives the result and the new state."""
    sos = np.ascontiguousarray(sos, np.float64)
    y, state = np.array(x, np.float64, order="C"), np.array(zi, np.float64, order="C")
    if sos.shape[1:] != (6,) or state.shape != (len(y), len(sos), 2):
        raise ValueError(f"shapes don't fit: {sos.shape}, {y.shape}, {state.shape}")
    _run(sos.ctypes.data, len(sos), y.ctypes.data, *y.shape, state.ctypes.data)
    return y, state
