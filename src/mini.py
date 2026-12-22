"""The floating player: a small window that stays on top of whatever you're doing.

SCREEN CONTRACT
- JOB: see what's playing, pause or skip, without going back to the app.
- SEE FIRST: the song name and the play button.
- ON TAP: the sound's name opens the presets; the corner icon goes back to the full window.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from . import settings
from .app import NAME
from .frame import GlassWindow
from .widgets import C, ElidedLabel, IconButton, PlayButton, SkipButton, played_brush, set_role


class _Line(QtWidgets.QWidget):
    """Where the song is. Click to jump."""

    seek = QtCore.Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self.fraction = 0.0
        self.setFixedHeight(12)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("Song position")

    def set_fraction(self, f: float) -> None:
        if round(f * self.width()) != round(self.fraction * self.width()):
            self.fraction = f
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        y = self.height() / 2 - 2
        p.setBrush(QtGui.QColor(C["groove"]))
        p.drawRoundedRect(QtCore.QRectF(0, y, self.width(), 4), 2, 2)
        if self.fraction > 0:
            p.setBrush(played_brush(self.width()))
            p.drawRoundedRect(QtCore.QRectF(0, y, max(4.0, self.width() * min(1.0, self.fraction)), 4), 2, 2)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        self.seek.emit(min(max(e.position().x() / max(1, self.width()), 0.0), 1.0))
        e.accept()


class MiniPlayer(GlassWindow, QtWidgets.QWidget):
    play_pause = QtCore.Signal()
    next = QtCore.Signal()
    previous = QtCore.Signal()
    seek = QtCore.Signal(float)
    expand = QtCore.Signal()

    def __init__(self, sound_menu: QtWidgets.QMenu) -> None:
        Flag = QtCore.Qt.WindowType
        super().__init__(None, Flag.Tool | Flag.CustomizeWindowHint | Flag.WindowTitleHint
                         | Flag.WindowStaysOnTopHint)
        self.setWindowTitle(NAME)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setFixedSize(380, 128)
        self.set_up_glass(resizable=False)
        self._drag: QtCore.QPoint | None = None
        self._placed = False
        self.strip = 0                       # all of it moves the window, and Qt does that

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 10, 12, 10)
        lay.setSpacing(4)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(2)
        self.title = ElidedLabel("mini")
        top.addWidget(self.title, 1)
        back = IconButton("expand", "Back to the full window", 28)
        back.clicked.connect(self.expand)
        top.addWidget(back)
        close = IconButton("close", "Close the floating player", 28)
        close.clicked.connect(self.close)
        top.addWidget(close)
        lay.addLayout(top)

        self.line = _Line()
        self.line.seek.connect(self.seek)
        row = QtWidgets.QHBoxLayout()
        row.setContentsMargins(0, 0, 6, 0)
        row.addWidget(self.line)
        lay.addLayout(row)

        bottom = QtWidgets.QGridLayout()
        bottom.setColumnStretch(0, 1)
        bottom.setColumnStretch(2, 1)
        self.sound = set_role(QtWidgets.QPushButton(), "kind", "link")
        self.sound.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.sound.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.sound.setToolTip("Change the sound")
        self.sound.clicked.connect(lambda: sound_menu.popup(
            self.sound.mapToGlobal(QtCore.QPoint(0, self.sound.height()))))
        bottom.addWidget(self.sound, 0, 0, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        keys = QtWidgets.QHBoxLayout()
        keys.setSpacing(6)
        self.prev_btn, self.play_btn, self.next_btn = SkipButton(False), PlayButton(size=44), SkipButton(True)
        self.prev_btn.clicked.connect(self.previous)
        self.play_btn.clicked.connect(self.play_pause)
        self.next_btn.clicked.connect(self.next)
        for b in (self.prev_btn, self.play_btn, self.next_btn):
            keys.addWidget(b)
        bottom.addLayout(keys, 0, 1)
        self.time = set_role(QtWidgets.QLabel(), "role", "muted")
        self.time.setContentsMargins(0, 0, 6, 0)
        bottom.addWidget(self.time, 0, 2, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        lay.addLayout(bottom)

    def paintEvent(self, event) -> None:  # noqa: N802
        self.paint_glass(event)

    # --- place on screen ---------------------------------------------------------------------
    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.dress(C["name"].endswith("dark"))
        self.setFocus()
        if not self._placed:
            self._placed = True
            self._place()

    def _place(self) -> None:
        """Where it was last time, or the bottom right corner. Never off screen."""
        at = settings.pair("window/mini_position")
        screen = QtGui.QGuiApplication.screenAt(QtCore.QPoint(*at) + self.rect().center()) if at else None
        area = (screen or QtGui.QGuiApplication.primaryScreen()).availableGeometry()
        if screen is None:
            at = (area.right() - self.width() - 20, area.bottom() - self.height() - 20)
        self.move(min(max(at[0], area.left()), area.right() - self.width()),
                  min(max(at[1], area.top()), area.bottom() - self.height()))

    def remember_place(self) -> None:
        if self._placed:
            settings.put("window/mini_position", f"{self.x()},{self.y()}")

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            handle = self.windowHandle()
            if handle is None or not handle.startSystemMove():       # Wayland only allows this way
                self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._drag = None

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        self.expand.emit()

    def closeEvent(self, event) -> None:  # noqa: N802
        self.remember_place()
        super().closeEvent(event)

    def hideEvent(self, event) -> None:  # noqa: N802
        self.remember_place()
        super().hideEvent(event)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        key = e.key()
        if key == QtCore.Qt.Key.Key_Space:
            self.play_pause.emit()
        elif key in (QtCore.Qt.Key.Key_N, QtCore.Qt.Key.Key_P):
            (self.next if key == QtCore.Qt.Key.Key_N else self.previous).emit()
        elif key == QtCore.Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(e)
