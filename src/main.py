"""Sloreba — entry point.

Run with:  ./run.sh [song]  on Linux,  .\run.ps1 [song]  on Windows
           (or: python -m src.main [song])
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6 import QtGui, QtWidgets

from . import settings
from .about import log_folder
from .app import ICON, MAKER, NAME, SLUG, VERSION
from .main_window import MainWindow
from .single import NoAnswer, become_the_app


def main() -> int:
    _log_without_console()
    if sys.platform == "win32":
        # Its own taskbar identity, so Windows shows this app's icon and not Python's.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{MAKER}.{NAME}")
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName(NAME)
    app.setApplicationVersion(VERSION)
    app.setDesktopFileName(SLUG)             # matches sloreba.desktop -> right dock icon
    app.setWindowIcon(QtGui.QIcon.fromTheme(SLUG, QtGui.QIcon(str(ICON))))
    app.setQuitOnLastWindowClosed(False)     # the window can be closed while music plays on
    if "--version" in sys.argv:
        print(NAME, VERSION)
        return 0
    if "--check" in sys.argv:
        return _check()
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    path = os.path.abspath(args[0]) if args else ""
    try:
        listener = become_the_app(path)
    except NoAnswer:
        QtWidgets.QMessageBox.warning(
            None, NAME, f"{NAME} is already open but isn't answering. Close it in the Task Manager and try again."
            if sys.platform == "win32" else f"{NAME} is already open but isn't answering. Close it and try again.")
        return 1
    if listener is None:
        return 0
    os.chdir(Path.home())                    # not Downloads: programs there must never be picked up
    settings.adopt_old_settings()
    window = MainWindow(open_path=path or None)
    listener.opened.connect(window.open_external)
    window.quitting.connect(listener.close)
    window.quitting.connect(app.quit)
    app.commitDataRequest.connect(window.session_ends)
    app.aboutToQuit.connect(window.shut_down)
    window.show()
    code = app.exec()
    _end(code)
    return code


def _end(code: int) -> None:
    """End the process now. Skips interpreter teardown: the audio thread and native libraries
    are already shut down by then, and a normal exit can still trip over them."""
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:                       # None in Sloreba.exe if the log failed
            stream.flush()
    # os._exit skips Python's atexit, which is where sounddevice shuts PortAudio down: do it
    # here so the sound card is released properly.
    sd = sys.modules.get("sounddevice")
    if sd is not None:
        try:
            sd._terminate()
        except sd.PortAudioError:                    # already down
            pass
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


def _check() -> int:
    """Used on every release: does the packaged app have all its parts? Opens no window."""
    import numpy as np

    from .audio_io import can_decode_everything, render
    from .dsp import Params

    t = np.arange(44100) / 44100
    song = np.stack([np.sin(2 * np.pi * 220 * t) * 0.3] * 2).astype(np.float32)
    out = render(song, 44100, Params(speed=0.85, reverb=0.4, bass=0.3))
    window = MainWindow()                    # builds every screen, without showing it
    window.player.close()
    ok = out is not None and out.shape[1] > 44100 and ICON.exists()
    print(f"{NAME} {VERSION}: {'ok' if ok else 'BROKEN'}, every format: {can_decode_everything()}", flush=True)
    _end(0 if ok else 1)
    return 1


def _log_without_console() -> None:
    """The packaged app has no console, so Python's stdout/stderr are None: anything printed
    (error reports included) would be lost. Send it to a log file instead. The previous run's
    log is kept beside it, so a crash can still be reported after restarting."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    try:
        folder = log_folder()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{SLUG}.log"
        if path.exists() and path.stat().st_size:
            path.replace(folder / f"{SLUG}-previous.log")
        log = open(path, "w", encoding="utf-8", buffering=1)  # noqa: SIM115
    except OSError:
        return
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log


if __name__ == "__main__":
    raise SystemExit(main())
