"""Application entry point.

Run with:  python -m src.main   (from the project root)
       or:  ./run.sh
"""

from __future__ import annotations

import sys

from PySide6 import QtWidgets

from .main_window import MainWindow


def main() -> int:
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Slowed + Reverb + Bass Boost")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
