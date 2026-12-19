"""Slowverb — entry point.

Run with:  ./run.sh [song]  on Linux,  .\run.ps1 [song]  on Windows
           (or: python -m src.main [song])
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6 import QtGui, QtWidgets

from .main_window import MainWindow

# In Slowverb.exe (PyInstaller) the assets sit next to the unpacked code, not in the repo.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ICON = ROOT / "assets" / "slowverb.svg"


def main() -> int:
    _log_without_console()
    if sys.platform == "win32":
        # Its own taskbar identity, so Windows shows the Slowverb icon and not Python's.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Kairoscape.Slowverb")
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Slowverb")
    app.setDesktopFileName("slowverb")       # matches slowverb.desktop -> right dock icon
    app.setWindowIcon(QtGui.QIcon.fromTheme("slowverb", QtGui.QIcon(str(ICON))))
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    window = MainWindow(open_path=args[0] if args else None)
    window.show()
    code = app.exec()
    # Skip interpreter teardown: the audio thread and native libs are already shut down, and
    # a normal exit only prints noise from the Rubber Band bindings.
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:                       # None in Slowverb.exe if the log failed
            stream.flush()
    # os._exit skips Python's atexit, which is where sounddevice shuts PortAudio down: do it
    # here so the sound card is released properly.
    import sounddevice as sd

    sd._terminate()
    if sys.platform == "win32":
        # On Windows os._exit still runs every native library's unload code, and one of them
        # (with its thread still alive) crashes there now and then: exit code 0xC0000005.
        # Everything is saved and flushed by now, so end the process without that step.
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wintypes.HANDLE           # 64-bit handle, not an int
        k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
        k32.TerminateProcess(k32.GetCurrentProcess(), code & 0xFFFFFFFF)
    os._exit(code)


def _log_without_console() -> None:
    """Slowverb.exe has no console, so Python's stdout/stderr are None: anything printed (error
    reports included) would be lost. Send it to a log file instead, fresh on every start:
    %LOCALAPPDATA%\\Kairoscape\\Slowverb\\slowverb.log"""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        folder = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Kairoscape" / "Slowverb"
        folder.mkdir(parents=True, exist_ok=True)
        log = open(folder / "slowverb.log", "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    except OSError:
        return
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log


if __name__ == "__main__":
    raise SystemExit(main())
