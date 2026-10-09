"""Small custom widgets and the app's stylesheet."""

from __future__ import annotations

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

BG = "#131118"
SURFACE = "#1d1a24"
SURFACE_HI = "#2a2633"
TEXT = "#efeaf6"
MUTED = "#9d95ab"
ACCENT = "#b98bff"
ACCENT_TEXT = "#170d26"
ERROR = "#ff8a8a"

STYLE = f"""
QWidget {{ color: {TEXT}; font-size: 14px; }}
QMainWindow, QDialog, QMessageBox, QScrollArea, QWidget#page {{ background: {BG}; border: none; }}
QFrame#card {{ background: {SURFACE}; border-radius: 18px; }}
QLabel[role="title"] {{ font-size: 22px; font-weight: 600; }}
QLabel[role="section"] {{ color: {MUTED}; font-size: 13px; font-weight: 600; letter-spacing: 0.5px; }}
QLabel[role="muted"] {{ color: {MUTED}; }}
QLabel[role="error"] {{ color: {ERROR}; }}

QPushButton {{
    background: {SURFACE_HI}; border: none; border-radius: 10px; padding: 9px 16px;
}}
QPushButton:hover {{ background: #353041; }}
QPushButton:disabled {{ color: #5f5869; background: {SURFACE}; }}
QPushButton[kind="primary"] {{
    background: {ACCENT}; color: {ACCENT_TEXT}; font-weight: 600; font-size: 15px;
    border-radius: 14px; padding: 14px 20px;
}}
QPushButton[kind="primary"]:hover {{ background: #c9a3ff; }}
QPushButton[kind="primary"]:disabled {{ background: #3a3347; color: #7d7489; }}
QPushButton[kind="link"] {{ background: transparent; color: {ACCENT}; padding: 4px 2px; }}
QPushButton[kind="link"]:hover {{ color: #d4b8ff; }}
QPushButton[kind="chip"] {{
    background: transparent; border: 1px solid #3b3546; border-radius: 16px; padding: 7px 14px;
}}
QPushButton[kind="chip"]:hover {{ background: {SURFACE_HI}; }}
QPushButton[kind="chip"]:checked {{
    background: #3a2c55; border-color: {ACCENT}; color: #e6d6ff;
}}

QSlider::groove:horizontal {{ height: 4px; background: #3b3546; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {TEXT}; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{ background: #ffffff; }}
QSlider:focus {{ outline: none; }}

QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 40px; height: 22px; border-radius: 11px; background: #3b3546; }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}

QToolButton {{ background: transparent; border: none; color: {MUTED}; padding: 6px 0; font-size: 14px; }}
QToolButton:hover {{ color: {TEXT}; }}

QProgressBar {{ background: #3b3546; border: none; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 4px; }}

QLineEdit {{
    background: {SURFACE_HI}; border: 1px solid transparent; border-radius: 10px; padding: 9px 12px;
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QListWidget {{ background: {BG}; border: none; outline: none; }}
QListWidget::item {{ border-radius: 10px; }}
QListWidget::item:hover {{ background: {SURFACE}; }}
QListWidget::item:selected {{ background: #3a2c55; color: {TEXT}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: #3b3546; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
"""


def set_role(widget: QtWidgets.QWidget, prop: str, value: str) -> QtWidgets.QWidget:
    widget.setProperty(prop, value)
    return widget


class Toggle(QtWidgets.QCheckBox):
    """A switch: the indicator is drawn as a pill with a sliding knob."""

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        opt = QtWidgets.QStyleOptionButton()
        self.initStyleOption(opt)
        r = self.style().subElementRect(QtWidgets.QStyle.SubElement.SE_CheckBoxIndicator, opt, self)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(ACCENT_TEXT if self.isChecked() else TEXT))
        d = r.height() - 6
        x = r.right() - d - 3 if self.isChecked() else r.left() + 3
        p.drawEllipse(QtCore.QRectF(x, r.top() + 3, d, d))


class PlayButton(QtWidgets.QAbstractButton):
    """Big round play/pause button."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.playing = False
        self.setFixedSize(68, 68)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Play")

    def set_playing(self, playing: bool) -> None:
        if playing != self.playing:
            self.playing = playing
            self.setAccessibleName("Pause" if playing else "Play")
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        base = QtGui.QColor(TEXT if self.isEnabled() else "#4a4455")
        if self.isEnabled() and self.underMouse():
            base = QtGui.QColor("#ffffff")
        p.setBrush(base)
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        p.setBrush(QtGui.QColor(BG))
        c = QtCore.QPointF(self.width() / 2, self.height() / 2)
        if self.playing:
            for dx in (-7, 3):
                p.drawRoundedRect(QtCore.QRectF(c.x() + dx, c.y() - 11, 5, 22), 1.5, 1.5)
        else:
            tri = QtGui.QPolygonF([
                QtCore.QPointF(c.x() - 7, c.y() - 12),
                QtCore.QPointF(c.x() - 7, c.y() + 12),
                QtCore.QPointF(c.x() + 13, c.y()),
            ])
            p.drawPolygon(tri)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()


class Waveform(QtWidgets.QWidget):
    """Song overview with a playhead. Click or drag to jump."""

    seek = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(64)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._peaks = np.zeros(0)
        self._fraction = 0.0
        self.setAccessibleName("Song position")

    def set_audio(self, audio: np.ndarray | None, buckets: int = 160) -> None:
        if audio is None or audio.shape[1] < buckets:
            self._peaks = np.zeros(0)
        else:
            mono = np.abs(audio).max(axis=0)
            usable = (len(mono) // buckets) * buckets
            rmsv = np.sqrt((mono[:usable].reshape(buckets, -1) ** 2).mean(axis=1))
            self._peaks = rmsv / (rmsv.max() or 1.0)
        self.update()

    def set_fraction(self, f: float) -> None:
        if abs(f - self._fraction) > 1e-4:
            self._fraction = f
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        w, h = self.width(), self.height()
        n = len(self._peaks)
        if n == 0:
            p.setBrush(QtGui.QColor("#3b3546"))
            p.drawRoundedRect(QtCore.QRectF(0, h / 2 - 1, w, 2), 1, 1)
            return
        step = w / n
        bar = max(1.5, step * 0.6)
        played = QtGui.QColor(ACCENT)
        rest = QtGui.QColor("#4a4357")
        for i, v in enumerate(self._peaks):
            bh = max(3.0, (0.12 + 0.88 * float(v)) * h)
            x = i * step + (step - bar) / 2
            p.setBrush(played if (i + 0.5) / n <= self._fraction else rest)
            p.drawRoundedRect(QtCore.QRectF(x, (h - bh) / 2, bar, bh), bar / 2, bar / 2)

    def _emit(self, x: float) -> None:
        f = min(max(x / max(1, self.width()), 0.0), 1.0)
        self._fraction = f
        self.update()
        self.seek.emit(f)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if len(self._peaks):
            self._emit(e.position().x())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if len(self._peaks) and e.buttons() & QtCore.Qt.MouseButton.LeftButton:
            self._emit(e.position().x())


class SliderRow(QtWidgets.QWidget):
    """Label · slider · value, mapping an int slider onto a float range."""

    changed = QtCore.Signal(float)

    def __init__(self, label: str, lo: float, hi: float, step: float, fmt, parent=None) -> None:
        super().__init__(parent)
        self._lo, self._step, self._fmt = lo, step, fmt
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(14)
        name = QtWidgets.QLabel(label)
        name.setFixedWidth(64)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, round((hi - lo) / step))
        self.slider.setAccessibleName(label)
        self.value = set_role(QtWidgets.QLabel(), "role", "muted")
        self.value.setFixedWidth(64)
        self.value.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(name)
        lay.addWidget(self.slider, 1)
        lay.addWidget(self.value)
        self.slider.valueChanged.connect(self._on_change)
        self.set_value(lo)

    def _on_change(self, i: int) -> None:
        v = self._lo + i * self._step
        self.value.setText(self._fmt(v))
        self.changed.emit(v)

    def set_value(self, v: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(round((v - self._lo) / self._step))
        self.slider.blockSignals(False)
        self.value.setText(self._fmt(v))


class FlowLayout(QtWidgets.QLayout):
    """Wraps children onto new lines (for the preset chips)."""

    def __init__(self, parent=None, spacing: int = 8) -> None:
        super().__init__(parent)
        self._items: list[QtWidgets.QLayoutItem] = []
        self._spacing = spacing
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, i):  # noqa: N802
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):  # noqa: N802
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._layout(QtCore.QRect(0, 0, width, 0), dry=True)

    def setGeometry(self, rect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._layout(rect, dry=False)

    def sizeHint(self):  # noqa: N802
        return self.minimumSize()

    def minimumSize(self):  # noqa: N802
        s = QtCore.QSize()
        for it in self._items:
            s = s.expandedTo(it.minimumSize())
        return s

    def _layout(self, rect, dry: bool) -> int:
        x, y, line = rect.x(), rect.y(), 0
        for it in self._items:
            hint = it.sizeHint()
            if x + hint.width() > rect.right() + 1 and line > 0:
                x, y, line = rect.x(), y + line + self._spacing, 0
            if not dry:
                it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y), hint))
            x += hint.width() + self._spacing
            line = max(line, hint.height())
        return y + line - rect.y()
