"""Sloreba — entry point.

Run with:  ./run.sh [song]  on Linux,  .\run.ps1 [song]  on Windows
           (or: python -m src.main [song])
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import one_thread  # noqa: F401, I001 - first: it decides how numpy loads

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from . import linux, settings, themes, updates
from .about import log_folder
from .app import ICON, MAKER, NAME, SLUG, VERSION
from .main_window import MainWindow
from .single import NoAnswer, ask_to_quit, become_the_app
from .widgets import load_font

STILL_BUSY = 3                               # exit code of --quit, known to the installers


def main() -> int:
    if "--quit" in sys.argv:                 # the installers, before they replace or remove files
        _app = QtCore.QCoreApplication(sys.argv[:1])
        return 0 if ask_to_quit() else STILL_BUSY
    _log_without_console()
    if sys.platform == "win32":
        # Its own taskbar identity, so Windows shows this app's icon and not Python's.
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"{MAKER}.{NAME}")
    with linux.like_the_desktop():
        app = QtWidgets.QApplication(sys.argv)
    _own_libraries_stay_ours()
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
    load_font()
    os.chdir(Path.home())                    # not Downloads: programs there must never be picked up
    settings.adopt_old_settings()
    window = MainWindow(open_path=path or None)
    listener.opened.connect(window.open_external)
    listener.busy = window.saving
    listener.quit_asked.connect(window.shut_down)
    window.quitting.connect(listener.close)
    window.quitting.connect(app.quit)
    app.commitDataRequest.connect(window.session_ends)
    app.aboutToQuit.connect(window.shut_down)
    if not path:
        window.resume()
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


def _own_libraries_stay_ours() -> None:
    """The packaged Linux app points variables such as LD_LIBRARY_PATH at its own files. Programs
    it starts (the browser, the file manager) must not load those. This process has read them."""
    ours = getattr(sys, "_MEIPASS", None)
    if ours is None or sys.platform == "win32":
        return
    for name in ("LD_LIBRARY_PATH", "QT_PLUGIN_PATH", "QML2_IMPORT_PATH"):
        if ours in os.environ.get(name, ""):
            before = os.environ.pop(name + "_ORIG", "")
            if before:
                os.environ[name] = before
            else:
                del os.environ[name]


def _sound_library() -> str:
    """"ok", or what is wrong with it. A build machine has no sound card: that is not a fault."""
    try:
        import sounddevice  # noqa: F401
    except (ImportError, OSError) as exc:
        return str(exc)
    except Exception as exc:                 # PortAudioError: loaded, but no sound service runs
        return "ok" if type(exc).__name__ == "PortAudioError" else repr(exc)
    return "ok"


def _check() -> int:
    """Used on every release: does the packaged app have all its parts? Opens no window."""
    import numpy as np

    from .art import snail
    from .audio_io import can_decode_everything, render
    from .dsp import Params

    t = np.arange(44100) / 44100
    song = np.stack([np.sin(2 * np.pi * 220 * t) * 0.3] * 2).astype(np.float32)
    out = render(song, 44100, Params(speed=0.85, reverb=0.4, bass=0.3))
    load_font()
    # Where Cabin is installed too, Qt tells the two apart by their makers: "Cabin [IMPA]".
    font = QtGui.QFontInfo(QtGui.QFont("Cabin")).family().split(" [")[0] == "Cabin"
    looks = len(themes.included())
    window = MainWindow()                    # builds every screen, without showing it
    window.player.close()
    sound = _sound_library()
    kinds = {bytes(k.data()) for k in QtGui.QImageReader.supportedImageFormats()}
    covers = {b"jpeg", b"png", b"webp"} <= kinds and not snail("#FFFFFF", 64).isNull()     # and what is there without one
    safe = updates.secure()                  # needed to ask GitHub for new versions
    ok = (safe and covers and out is not None and out.shape[1] > 44100 and ICON.exists() and sound == "ok" and font
          and looks >= 10)
    print(f"{NAME} {VERSION}: {'ok' if ok else 'BROKEN'}, every format: {can_decode_everything()}, "
          f"sound library: {sound}, font: {font}, themes: {looks}, covers: {covers}, secure connections: {safe}", flush=True)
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
