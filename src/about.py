"""About: version, where it lives, and the licences it stands on."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from .app import ICON, MAKER, NAME, ROOT, TAGLINE, URL, VERSION
from .frame import keep_small
from .widgets import set_role


def log_folder() -> Path:
    base = os.environ.get("LOCALAPPDATA") if sys.platform == "win32" else os.environ.get("XDG_STATE_HOME")
    return Path(base or Path.home() / ".local" / "state") / MAKER / NAME


class AboutDialog(QtWidgets.QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"About {NAME}")
        lay = QtWidgets.QVBoxLayout(self)
        keep_small(self)
        lay.setContentsMargins(32, 28, 32, 24)
        lay.setSpacing(6)
        center = QtCore.Qt.AlignmentFlag.AlignCenter
        logo = QtWidgets.QLabel()
        logo.setPixmap(QtGui.QIcon(str(ICON)).pixmap(72, 72))
        lay.addWidget(logo, 0, center)
        lay.addSpacing(6)
        for text, role in ((NAME, "title"), (f"Version {VERSION} by {MAKER}", "muted")):
            lay.addWidget(set_role(QtWidgets.QLabel(text), "role", role), 0, center)
        lay.addSpacing(8)
        words = QtWidgets.QLabel(
            f"{TAGLINE} It works offline. All it ever asks the internet is whether "
            "there is a new version. You can turn that off in the settings.\n\n"
            "Free software under the GNU GPL, version 3 or later. It uses Qt, Rubber Band, pedalboard "
            "and other open source libraries.")
        words.setWordWrap(True)
        words.setAlignment(center)
        words.setMinimumWidth(340)
        lay.addWidget(words)
        lay.addSpacing(10)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(18)
        row.addStretch(1)
        links = [("Website", lambda: QtGui.QDesktopServices.openUrl(QtCore.QUrl(URL)))]
        for folder in (ROOT / "licenses", ROOT):
            notices = folder / ("THIRD_PARTY.md" if folder != ROOT else "LICENSE")
            if notices.exists():
                target = folder if folder != ROOT else notices
                links.append(("Licences", lambda t=target: _open(t)))
                break
        if log_folder().is_dir():
            links.append(("Log folder", lambda: _open(log_folder())))
        for text, fn in links:
            b = set_role(QtWidgets.QPushButton(text), "kind", "link")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _checked=False, f=fn: f())
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)


def _open(path: Path) -> None:
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path)))
