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
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    raise SystemExit(main())
