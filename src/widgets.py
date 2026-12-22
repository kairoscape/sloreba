"""Small custom widgets and the app's stylesheet."""

from __future__ import annotations

from html import escape

import numpy as np
from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

# Two palettes; C is the one in use. Painted widgets read C when they draw, so switching
# theme (set_theme) and repainting changes everything at once.
DARK = {
    "bg": "#131118", "surface": "#1d1a24", "surface_hi": "#2a2633", "text": "#efeaf6",
    "muted": "#9d95ab", "accent": "#b98bff", "accent_text": "#170d26", "error": "#ff8a8a",
    "hover": "#353041", "disabled_text": "#5f5869", "primary_hover": "#c9a3ff",
    "primary_disabled_bg": "#3a3347", "primary_disabled_text": "#7d7489", "link_hover": "#d4b8ff",
    "line": "#3b3546", "chip_on_bg": "#3a2c55", "chip_on_text": "#e6d6ff",
    "handle": "#efeaf6", "handle_border": "#efeaf6", "handle_hover": "#ffffff",
    "play": "#efeaf6", "play_hover": "#ffffff", "off": "#4a4455", "wave_rest": "#4a4357",
    "lane_hint": "#6f677c", "ring": "#ffffff", "playing_bg": "#2a2238",
}
LIGHT = {
    "bg": "#f5f3f9", "surface": "#ffffff", "surface_hi": "#ebe7f2", "text": "#1d1826",
    "muted": "#6b6379", "accent": "#7445e8", "accent_text": "#ffffff", "error": "#c23636",
    "hover": "#e0daea", "disabled_text": "#a9a2b6", "primary_hover": "#6234d6",
    "primary_disabled_bg": "#e4dfee", "primary_disabled_text": "#a39cb0", "link_hover": "#5528c4",
    "line": "#d8d2e2", "chip_on_bg": "#ece3ff", "chip_on_text": "#3d1d94",
    "handle": "#ffffff", "handle_border": "#bdb4cb", "handle_hover": "#f1ecfa",
    "play": "#1d1826", "play_hover": "#3a3148", "off": "#c9c2d4", "wave_rest": "#cdc6d8",
    "lane_hint": "#9890a6", "ring": "#1d1826", "playing_bg": "#ece3ff",
}
C: dict = dict(DARK)


def set_theme(name: str) -> str:
    """Switch to "light" or "dark"; returns the stylesheet to apply."""
    C.clear()
    C.update(LIGHT if name == "light" else DARK)
    return make_style(C)


def make_style(c: dict) -> str:
    return f"""
QWidget {{ color: {c['text']}; font-size: 14px; }}
QMainWindow, QDialog, QMessageBox, QScrollArea, QWidget#page {{ background: {c['bg']}; border: none; }}
QFrame#card {{ background: {c['surface']}; border-radius: 18px; }}
QLabel[role="title"] {{ font-size: 22px; font-weight: 600; }}
QLabel[role="section"] {{ color: {c['muted']}; font-size: 13px; font-weight: 600; letter-spacing: 0.5px; }}
QLabel[role="muted"] {{ color: {c['muted']}; }}
QLabel[role="error"] {{ color: {c['error']}; }}

QPushButton {{
    background: {c['surface_hi']}; border: none; border-radius: 10px; padding: 9px 16px;
}}
QPushButton:hover {{ background: {c['hover']}; }}
/* The focus ring takes its 2 px from the padding, not from the text. */
QPushButton:focus {{ border: 2px solid {c['accent']}; padding: 7px 14px; }}
QToolButton:focus {{ border: 2px solid {c['accent']}; padding: 4px 0; }}
QPushButton[kind="primary"]:focus {{ border: 2px solid {c['text']}; padding: 12px 18px; }}
QPushButton[kind="link"]:focus {{ border: none; text-decoration: underline; padding: 4px 2px; }}
QPushButton:disabled {{ color: {c['disabled_text']}; background: {c['surface']}; }}
QPushButton[kind="primary"] {{
    background: {c['accent']}; color: {c['accent_text']}; font-weight: 600; font-size: 15px;
    border-radius: 14px; padding: 14px 20px;
}}
QPushButton[kind="primary"]:hover {{ background: {c['primary_hover']}; }}
QPushButton[kind="primary"]:disabled {{ background: {c['primary_disabled_bg']}; color: {c['primary_disabled_text']}; }}
QPushButton[kind="link"] {{ background: transparent; color: {c['accent']}; padding: 4px 2px; }}
QPushButton[kind="link"]:hover {{ color: {c['link_hover']}; }}
QPushButton[kind="chip"] {{
    background: transparent; border: 1px solid {c['line']}; border-radius: 16px; padding: 7px 14px;
}}
QPushButton[kind="chip"]:hover {{ background: {c['surface_hi']}; }}
QPushButton[kind="chip"]:checked {{
    background: {c['chip_on_bg']}; border-color: {c['accent']}; color: {c['chip_on_text']};
}}

QSlider::groove:horizontal {{ height: 4px; background: {c['line']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {c['handle']}; border: 1px solid {c['handle_border']}; width: 18px; height: 18px; margin: -7px 0; border-radius: 9px;
}}
QSlider::handle:horizontal:hover {{ background: {c['handle_hover']}; }}
QSlider::handle:horizontal:focus {{ border: 2px solid {c['accent']}; }}

QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 40px; height: 22px; border-radius: 11px; background: {c['line']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; }}

QToolButton {{ background: transparent; border: none; color: {c['muted']}; padding: 6px 0; font-size: 14px; }}
QToolButton:hover {{ color: {c['text']}; }}

QProgressBar {{ background: {c['line']}; border: none; border-radius: 4px; height: 8px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 4px; }}

QLineEdit {{
    background: {c['surface_hi']}; border: 1px solid transparent; border-radius: 10px; padding: 9px 12px;
}}
QLineEdit:focus {{ border-color: {c['accent']}; }}
QDoubleSpinBox, QComboBox {{
    background: {c['surface_hi']}; border: 1px solid transparent; border-radius: 10px; padding: 7px 10px;
}}
QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c['surface_hi']}; selection-background-color: {c['chip_on_bg']}; border: none; }}
QMenu {{ background: {c['surface_hi']}; border: 1px solid {c['line']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['chip_on_bg']}; }}
QFrame#editor {{ background: {c['surface_hi']}; border-radius: 14px; }}
QFrame#editor QLineEdit, QFrame#editor QDoubleSpinBox, QFrame#editor QComboBox {{
    background: {c['bg']}; padding: 6px 8px;
}}
QListWidget {{ background: {c['bg']}; border: none; outline: none; }}
QListWidget::item {{ border-radius: 10px; }}
QListWidget::item:hover {{ background: {c['surface']}; }}
QListWidget::item:selected {{ background: {c['chip_on_bg']}; color: {c['text']}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: {c['line']}; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QFrame#sidebar {{ background: {c['surface']}; border: none; }}
QLabel[role="album"] {{ font-size: 17px; font-weight: 600; }}
QListWidget#tracks {{ background: transparent; }}
QListWidget#tracks::item {{ border-radius: 8px; }}
QListWidget#tracks::item:hover {{ background: {c['surface_hi']}; }}
QFrame#mini {{ background: {c['surface']}; border: 1px solid {c['line']}; border-radius: 16px; }}
QLabel[role="mini"] {{ font-size: 14px; font-weight: 600; }}
QToolTip {{ background: {c['surface_hi']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px; }}
QListWidget#tracks:focus {{ border: none; }}
QListWidget#tracks::item:selected {{ background: {c['playing_bg']}; }}
"""


def current_style() -> str:
    return make_style(C)



def set_role(widget: QtWidgets.QWidget, prop: str, value: str) -> QtWidgets.QWidget:
    widget.setProperty(prop, value)
    return widget


def tip(widget, text: str) -> None:
    """A tooltip with text from outside the app (names, paths): shown as is, never as HTML."""
    widget.setToolTip(f"<qt>{escape(text)}</qt>")


def plain(text: str = "", role: str | None = None) -> QtWidgets.QLabel:
    """A label that shows its text as is. Qt would otherwise run HTML found in a song's title."""
    label = QtWidgets.QLabel()
    label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    label.setText(text)
    return set_role(label, "role", role) if role else label


class ElidedLabel(QtWidgets.QWidget):
    """One line of text that ends in "…" when there is no room, so it can never widen the window."""

    def __init__(self, role: str = "", mode=QtCore.Qt.TextElideMode.ElideRight,
                 align=QtCore.Qt.AlignmentFlag.AlignLeft, parent=None) -> None:
        super().__init__(parent)
        self._full, self._mode = "", mode
        self._label = plain(role=role or None)
        self._label.setAlignment(align | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self._label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._label)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Preferred)

    def text(self) -> str:
        return self._full

    def setText(self, text: str) -> None:  # noqa: N802 - same name as QLabel's
        self._full = " ".join(text.split())
        tip(self, text)
        self.updateGeometry()
        self._fit()

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        self._label.ensurePolished()
        fm = self._label.fontMetrics()
        return QtCore.QSize(fm.horizontalAdvance(self._full) + 4, fm.height() + 2)

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802
        return QtCore.QSize(20, self.sizeHint().height())

    def _fit(self) -> None:
        self._label.setText(self._label.fontMetrics().elidedText(self._full, self._mode, max(0, self.width())))

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        self._fit()

    def changeEvent(self, e) -> None:  # noqa: N802
        super().changeEvent(e)
        if e.type() in (QtCore.QEvent.Type.FontChange, QtCore.QEvent.Type.StyleChange):
            self._fit()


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
        p.setBrush(QtGui.QColor(C["accent_text"] if self.isChecked() else C["text"]))
        d = r.height() - 6
        x = r.right() - d - 3 if self.isChecked() else r.left() + 3
        p.drawEllipse(QtCore.QRectF(x, r.top() + 3, d, d))


class PlayButton(QtWidgets.QAbstractButton):
    """Round play/pause button."""

    def __init__(self, parent=None, size: int = 68) -> None:
        super().__init__(parent)
        self.playing = False
        self._k = size / 68
        self.setFixedSize(size, size)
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
        base = QtGui.QColor(C["play"] if self.isEnabled() else C["off"])
        if self.isEnabled() and self.underMouse():
            base = QtGui.QColor(C["play_hover"])
        p.setBrush(base)
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        p.setBrush(QtGui.QColor(C["bg"]))
        p.scale(self._k, self._k)
        c = QtCore.QPointF(34, 34)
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


class SkipButton(QtWidgets.QAbstractButton):
    """Previous / next song: a bar and a triangle, drawn so it looks the same everywhere."""

    def __init__(self, forward: bool, parent=None) -> None:
        super().__init__(parent)
        self.forward = forward
        self.setFixedSize(44, 44)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setAccessibleName("Next song" if forward else "Previous song")
        self.setToolTip("Next song (N)" if forward else "Previous song (P)")

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        if self.isEnabled() and self.underMouse():
            p.setBrush(QtGui.QColor(C["surface_hi"]))
            p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        p.setBrush(QtGui.QColor(C["text"] if self.isEnabled() else C["off"]))
        c = QtCore.QPointF(self.width() / 2, self.height() / 2)
        s = 1 if self.forward else -1               # mirror for "previous"
        p.drawPolygon(QtGui.QPolygonF([
            QtCore.QPointF(c.x() - 6 * s, c.y() - 8),
            QtCore.QPointF(c.x() - 6 * s, c.y() + 8),
            QtCore.QPointF(c.x() + 5 * s, c.y()),
        ]))
        bar_x = c.x() + 5 * s - (0 if self.forward else 2.5)
        p.drawRoundedRect(QtCore.QRectF(bar_x, c.y() - 8, 2.5, 16), 1, 1)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()


# Line icons on a 24 x 24 grid, drawn for this app.
_ICONS = {
    "shuffle": '<path d="M3 7h3.5c1.6 0 2.8.7 3.7 2l3.6 6c.9 1.3 2.1 2 3.7 2H21M3 17h3.5c1.6 0 2.8-.7 3.7-2l.3-.5'
               'M13.5 9.5l.3-.5c.9-1.3 2.1-2 3.7-2H21M18 4l3 3-3 3M18 14l3 3-3 3"/>',
    "repeat": '<path d="M4 11V9.5A3.5 3.5 0 0 1 7.5 6H20M17 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H4M7 21l-3-3 3-3"/>',
    "repeat_one": '<path d="M4 11V9.5A3.5 3.5 0 0 1 7.5 6H20M17 3l3 3-3 3M20 13v1.5a3.5 3.5 0 0 1-3.5 3.5H4M7 21l-3-3 3-3'
                  'M11 10.5l1.5-1v5"/>',
    "volume": '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11"/>',
    "volume_low": '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4.2 4.2 0 0 1 0 6"/>',
    "muted": '<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM16 9.5l5 5M21 9.5l-5 5"/>',
    "float": '<path d="M20 11V7a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h4M13 14h7a1 1 0 0 1 1 1v4a1 1 0 0 1-1 1h-7a1 1 0 0 1-1-1v-4a1 1 0 0 1 1-1z"/>',
    "expand": '<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
}


class IconButton(QtWidgets.QAbstractButton):
    """A quiet round button with a line icon. Checked: in the accent colour, with a dot below."""

    def __init__(self, icon: str, name: str, size: int = 36, parent=None) -> None:
        super().__init__(parent)
        self._icon = icon
        self._on = False
        self.setFixedSize(size, size)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(name)
        self.setToolTip(name)

    def set_state(self, icon: str, name: str, on: bool = False) -> None:
        if (icon, name, on) != (self._icon, self.accessibleName(), self._on):
            self._icon, self._on = icon, on
            self.setAccessibleName(name)
            self.setToolTip(name)
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w = self.width()
        if self.underMouse() or self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(C["accent"]), 2) if self.hasFocus() else QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["surface_hi"]))
            p.drawEllipse(self.rect().adjusted(1, 1, -2, -2))
        color = C["accent"] if self._on else C["text"] if self.underMouse() else C["muted"]
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="{color}" '
               f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONS[self._icon]}</g></svg>')
        side = round(w * 0.56)
        at = QtCore.QRectF((w - side) / 2, (w - side) / 2, side, side)
        QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(p, at)
        if self._on:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["accent"]))
            p.drawEllipse(QtCore.QPointF(w / 2, w - 4.5), 1.8, 1.8)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)


class VolumeButton(IconButton):
    """Volume: scroll over it, or click for a slider."""

    changed = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__("volume", "Volume", parent=parent)
        self._menu = QtWidgets.QMenu(self)
        box = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(box)
        lay.setContentsMargins(12, 8, 12, 8)
        self.slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setFixedWidth(150)
        self.slider.setAccessibleName("Volume")
        self.slider.valueChanged.connect(self._on_change)
        lay.addWidget(self.slider)
        action = QtWidgets.QWidgetAction(self._menu)
        action.setDefaultWidget(box)
        self._menu.addAction(action)
        self.clicked.connect(self._show)
        self._wheel = 0

    def set_volume(self, v: float) -> None:
        self.slider.setValue(round(v * 100))
        self._sync()

    def _on_change(self, i: int) -> None:
        self._sync()
        self.changed.emit(i / 100)

    def _sync(self) -> None:
        v = self.slider.value()
        self.set_state("muted" if v == 0 else "volume_low" if v < 50 else "volume", f"Volume {v}%")

    def _show(self) -> None:
        size = self._menu.sizeHint()
        self._menu.popup(self.mapToGlobal(QtCore.QPoint((self.width() - size.width()) // 2, -size.height() - 4)))
        self.slider.setFocus()

    def wheelEvent(self, e) -> None:  # noqa: N802
        self._wheel += e.angleDelta().y()            # touchpads send many small steps
        notches = int(self._wheel / 120)
        self._wheel -= notches * 120
        self.slider.setValue(self.slider.value() + 5 * notches)
        e.accept()


class TrackList(QtWidgets.QListWidget):
    """The album list. Keeps only the keys that move through it, so Space still plays/pauses."""

    MINE = {QtCore.Qt.Key.Key_Up, QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Home, QtCore.Qt.Key.Key_End,
            QtCore.Qt.Key.Key_PageUp, QtCore.Qt.Key.Key_PageDown, QtCore.Qt.Key.Key_Return,
            QtCore.Qt.Key.Key_Enter}

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in self.MINE:
            super().keyPressEvent(e)
        else:
            e.ignore()


class Waveform(QtWidgets.QWidget):
    """Song overview with a playhead. Click or drag to jump."""

    seek = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(64)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._peaks = np.zeros(0)
        self._fraction = 0.0
        self._bands: list[tuple[float, float, str]] = []   # (start, end) as fractions, colour
        self.setAccessibleName("Song position")

    def set_bands(self, bands: list[tuple[float, float, str]]) -> None:
        self._bands = bands
        self.update()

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
            p.setBrush(QtGui.QColor(C["line"]))
            p.drawRoundedRect(QtCore.QRectF(0, h / 2 - 1, w, 2), 1, 1)
            return
        for f0, f1, color in self._bands:
            c = QtGui.QColor(color)
            c.setAlpha(38)
            p.setBrush(c)
            p.drawRoundedRect(QtCore.QRectF(f0 * w, 0, max(2.0, (f1 - f0) * w), h), 6, 6)
        step = w / n
        bar = max(1.5, step * 0.6)
        played = QtGui.QColor(C["accent"])
        rest = QtGui.QColor(C["wave_rest"])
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
        self.slider.setMinimumHeight(26)                 # room for the whole knob
        self.slider.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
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


def fmt_precise(seconds: float) -> str:
    """1:02.5"""
    seconds = max(0.0, seconds)
    m, s = divmod(round(seconds, 1), 60)
    return f"{int(m)}:{s:04.1f}"


def parse_time(text: str) -> float | None:
    """'1:02.5', '62.5', '1:02' -> seconds."""
    text = text.strip().replace(",", ".")
    try:
        if ":" in text:
            m, s = text.split(":", 1)
            return int(m or 0) * 60 + float(s or 0)
        return float(text)
    except ValueError:
        return None


class TimeEdit(QtWidgets.QLineEdit):
    """A m:ss.s field. ↑/↓ or the mouse wheel nudge by 0.1 s (Shift: 1 s)."""

    edited = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._value = 0.0
        self.setFixedWidth(84)
        self.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.setToolTip("Type a time like 1:02.5 — ↑/↓ nudge by 0.1 s, Shift for 1 s")
        self.editingFinished.connect(self._commit)

    def set_seconds(self, v: float) -> None:
        self._value = v
        if not self.hasFocus() or not self.isModified():
            self.setText(fmt_precise(v))

    def _commit(self) -> None:
        v = parse_time(self.text())
        self.setModified(False)
        if v is None:
            self.setText(fmt_precise(self._value))
            return
        self.edited.emit(v)

    def _nudge(self, steps: int, coarse: bool) -> None:
        self.setModified(False)
        self.edited.emit(max(0.0, self._value + steps * (1.0 if coarse else 0.1)))

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (QtCore.Qt.Key.Key_Up, QtCore.Qt.Key.Key_Down):
            shift = bool(e.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            self._nudge(1 if e.key() == QtCore.Qt.Key.Key_Up else -1, shift)
            return
        super().keyPressEvent(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        if self.hasFocus():
            shift = bool(e.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier)
            self._nudge(1 if e.angleDelta().y() > 0 else -1, shift)
            e.accept()
        else:
            super().wheelEvent(e)


class MomentLane(QtWidgets.QWidget):
    """The moments (effects on parts of the song) as coloured bars under the waveform.

    Click a bar to select it, drag its middle to move it, drag its ends to resize it.
    Times are song seconds; overlapping moments stack onto extra rows.
    """

    changed = QtCore.Signal(object)     # tuple[Moment, ...] while dragging
    selected = QtCore.Signal(object)    # index or None

    ROW = 24
    GAP = 4
    EDGE = 7
    MIN_LEN = 0.5

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.moments: tuple = ()
        self.colors: dict[str, str] = {}
        self.labels: dict[str, str] = {}
        self.total = 1.0
        self.current: int | None = None
        self._drag: tuple[str, int, float] | None = None
        self._rows: list[int] = []
        self.setMouseTracking(True)
        self.setAccessibleName("Effects on parts of the song")
        self._relayout()

    def set_state(self, moments: tuple, total: float, current: int | None) -> None:
        self.moments, self.total, self.current = moments, max(total, 1e-6), current
        self._relayout()
        self.update()

    def _relayout(self) -> None:
        ends: list[float] = []
        self._rows = [0] * len(self.moments)
        for i in sorted(range(len(self.moments)), key=lambda i: self.moments[i].start):
            m = self.moments[i]
            row = next((r for r, e in enumerate(ends) if e <= m.start), len(ends))
            if row == len(ends):
                ends.append(m.end)
            else:
                ends[row] = m.end
            self._rows[i] = row
        rows = max(1, len(ends))
        self.setFixedHeight(rows * self.ROW + (rows - 1) * self.GAP)

    def _rect(self, i: int) -> QtCore.QRectF:
        m = self.moments[i]
        x0 = m.start / self.total * self.width()
        x1 = m.end / self.total * self.width()
        if x1 - x0 < 8:
            x1 = x0 + 8
        return QtCore.QRectF(x0, self._rows[i] * (self.ROW + self.GAP), x1 - x0, self.ROW)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if not self.moments:
            p.setPen(QtGui.QColor(C["lane_hint"]))
            p.drawText(self.rect(), QtCore.Qt.AlignmentFlag.AlignCenter,
                       "Effects on part of the song show up here")
            return
        order = [i for i in range(len(self.moments)) if i != self.current]
        if self.current is not None:
            order.append(self.current)
        for i in order:
            m = self.moments[i]
            r = self._rect(i)
            color = QtGui.QColor(self.colors.get(m.effect, C["accent"]))
            if i != self.current:
                color.setAlpha(170)
            p.setPen(QtGui.QPen(QtGui.QColor(C["ring"]), 2) if i == self.current else QtCore.Qt.PenStyle.NoPen)
            p.setBrush(color)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 7, 7)
            label = self.labels.get(m.effect, m.effect)
            fm = p.fontMetrics()
            if fm.horizontalAdvance(label) + 16 <= r.width():
                p.setPen(QtGui.QColor("#120f18"))
                p.drawText(r.adjusted(8, 0, -4, 0), QtCore.Qt.AlignmentFlag.AlignVCenter, label)
            else:                                   # too short: name it beside the bar
                p.setPen(QtGui.QColor(self.colors.get(m.effect, C["accent"])))
                room = self.width() - r.right() - 6
                if room >= fm.horizontalAdvance(label):
                    p.drawText(QtCore.QRectF(r.right() + 6, r.top(), room, r.height()),
                               QtCore.Qt.AlignmentFlag.AlignVCenter, label)
                else:
                    p.drawText(QtCore.QRectF(0, r.top(), r.left() - 6, r.height()),
                               QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignRight, label)

    def _hit(self, pos: QtCore.QPointF) -> tuple[int, str] | None:
        order = ([self.current] if self.current is not None else []) + [
            i for i in reversed(range(len(self.moments))) if i != self.current
        ]
        for i in order:
            r = self._rect(i)
            if r.adjusted(-3, 0, 3, 0).contains(pos):
                if pos.x() <= r.left() + self.EDGE:
                    return i, "start"
                if pos.x() >= r.right() - self.EDGE:
                    return i, "end"
                return i, "move"
        return None

    def _t(self, x: float) -> float:
        return min(max(x / max(1, self.width()) * self.total, 0.0), self.total)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        hit = self._hit(e.position())
        if hit is None:
            self._drag = None
            self.selected.emit(None)
            return
        i, mode = hit
        self._drag = (mode, i, self._t(e.position().x()) - self.moments[i].start)
        self.selected.emit(i)

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self._drag is None:
            hit = self._hit(e.position())
            shape = QtCore.Qt.CursorShape.ArrowCursor
            if hit:
                shape = (QtCore.Qt.CursorShape.SizeHorCursor if hit[1] != "move"
                         else QtCore.Qt.CursorShape.OpenHandCursor)
            self.setCursor(shape)
            return
        from dataclasses import replace

        mode, i, grab = self._drag
        m = self.moments[i]
        t = round(self._t(e.position().x()), 1)
        if mode == "start":
            m = replace(m, start=min(t, m.end - self.MIN_LEN))
        elif mode == "end":
            m = replace(m, end=max(t, m.start + self.MIN_LEN))
        else:
            length = m.end - m.start
            start = round(min(max(self._t(e.position().x()) - grab, 0.0), self.total - length), 1)
            m = replace(m, start=start, end=round(start + length, 2))
        self.changed.emit(self.moments[:i] + (m,) + self.moments[i + 1:])

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self._drag = None

    def resizeEvent(self, e) -> None:  # noqa: N802
        self.update()
