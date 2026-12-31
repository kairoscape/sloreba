"""Small custom widgets and the app's stylesheet."""

from __future__ import annotations

from html import escape

import numpy as np
from PySide6 import QtCore, QtGui, QtSvg, QtWidgets

from .app import ROOT
from .compact import part
from .themes import Theme

# The colours in use. Painted widgets read C when they draw, so switching theme (set_theme) and
# repainting changes everything at once.
C: dict = {}


def load_font() -> None:
    """Cabin comes with the app, so it looks the same on every computer."""
    for file in sorted((ROOT / "assets" / "fonts").glob("*.ttf")):
        QtGui.QFontDatabase.addApplicationFont(str(file))


def set_theme(theme: Theme, light: bool) -> str:
    """Switch to these colours; returns the stylesheet to apply."""
    C.clear()
    C.update(theme.palette(light))
    # Black and white only: thin outlines then, instead of areas in between, which would be grey.
    C["plain"] = C["accent"] == C["play"] and C["canvas_top"] == C["canvas_low"]
    if C["plain"]:
        C.update(surface_hi="transparent", chip_edge=C["off"], chip_on_bg=C["accent"], chip_on_ink=C["accent_text"],
                 chip_on_edge=C["accent"], playing_bg="transparent", menu=C["canvas_top"], bg=C["canvas_top"], side="transparent",
                 line=C["off"])
    else:
        C.update(chip_edge="transparent", chip_on_ink=C["text"])
    return make_style(C)


def make_style(c: dict) -> str:
    return f"""
QWidget {{ color: {c['text']}; font-family: "Cabin"; font-size: 14px; font-weight: 700; }}
QMainWindow, QScrollArea, QWidget#page {{ background: transparent; border: none; }}
QDialog, QMessageBox {{ background: {c['bg']}; }}
QLabel {{ background: transparent; }}
QLabel[role="title"] {{ font-size: 25px; font-weight: 700; }}
QLabel[role="album"] {{ font-size: 17px; font-weight: 700; }}
QLabel[role="mini"] {{ font-size: 15px; font-weight: 700; }}
QLabel[role="muted"] {{ color: {c['muted']}; font-size: 13px; font-weight: 600; }}
QLabel[role="good"] {{ color: {c['accent']}; }}
QLabel[role="error"] {{ color: {c['error']}; }}

QPushButton {{
    background: {c['surface_hi']}; border: 1px solid {c['chip_edge']}; border-radius: 15px; padding: 6px 14px; min-height: 18px;
}}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:focus {{ border-color: {c['accent']}; }}
QPushButton:disabled {{ color: {c['disabled_text']}; }}
QPushButton[kind="primary"] {{
    background: {c['accent']}; color: {c['accent_text']}; font-weight: 700; font-size: 15px;
    border: 2px solid {c['accent']}; border-radius: 19px; padding: 6px 24px; min-height: 22px;
}}
QPushButton[kind="primary"]:hover {{ background: {c['accent_far']}; border-color: {c['accent_far']}; }}
QPushButton[kind="primary"]:focus {{ border-color: {c['text']}; }}
QPushButton[kind="primary"]:disabled {{
    background: {c['hover']}; border-color: transparent; color: {c['disabled_text']};
}}
QPushButton[kind="link"] {{ background: transparent; border: none; color: {c['accent']}; padding: 4px 2px; }}
QPushButton[kind="link"]:hover {{ color: {c['text']}; }}
QPushButton[kind="link"]:focus {{ text-decoration: underline; }}
QPushButton[kind="chip"] {{ padding: 7px 12px; border-radius: 16px; color: {c['text']}; }}
QPushButton[kind="chip"]:checked {{
    background: {c['chip_on_bg']}; border-color: {c['chip_on_edge']}; color: {c['chip_on_ink']}; font-weight: 700;
}}
QPushButton[kind="chip"]:focus {{ border-color: {c['text']}; }}

QCheckBox {{ spacing: 10px; background: transparent; }}
QCheckBox::indicator {{ width: 40px; height: 22px; border-radius: 11px; background: {c['groove']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; }}

QProgressBar {{ background: {c['groove']}; border: none; border-radius: 3px; min-height: 6px; max-height: 6px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}

QLineEdit, QDoubleSpinBox, QComboBox {{
    background: {c['surface_hi']}; border: 1px solid {c['chip_edge']}; border-radius: 12px; padding: 8px 12px;
    selection-background-color: {c['accent']}; selection-color: {c['accent_text']};
}}
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
/* No arrows. Asking Qt for "no buttons" instead leaves the number one pixel of room. */
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: none; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {c['menu']}; selection-background-color: {c['chip_on_bg']}; selection-color: {c['chip_on_ink']}; border: none; }}
QFrame#update {{ background: {c['menu'] if c['plain'] else c['chip_on_bg']}; border: 1px solid {c['chip_on_edge']}; border-radius: 20px; }}
QFrame#editor {{ background: {c['surface_hi']}; border: 1px solid {c['chip_edge']}; border-radius: 14px; }}
QFrame#editor QLineEdit, QFrame#editor QDoubleSpinBox, QFrame#editor QComboBox {{ padding: 5px 8px; }}
QFrame#editor QDoubleSpinBox QLineEdit {{ background: transparent; border: none; padding: 0; }}

QMenu {{ background: {c['menu']}; border: 1px solid {c['line']}; border-radius: 12px; padding: 6px; }}
QMenu::item {{ padding: 8px 30px 8px 18px; border-radius: 8px; background: transparent; }}
QMenu::item:selected {{ background: {c['hover']}; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 5px 10px; }}
QToolTip {{ background: {c['menu']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px 7px; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border-radius: 10px; }}
QListWidget::item:hover {{ background: {c['surface_hi']}; }}
QListWidget::item:selected {{ background: {c['chip_on_bg'] if not c['plain'] else c['hover']}; color: {c['text']}; }}
QListWidget#tracks::item:selected {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {c['groove']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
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


def run(dialog: QtWidgets.QDialog) -> int:
    """Show it, wait for the answer, and let go of it: its parent would keep it until the app ends."""
    answer = dialog.exec()
    dialog.deleteLater()
    return answer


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
        m = self.contentsMargins()
        return QtCore.QSize(fm.horizontalAdvance(self._full) + 4 + m.left() + m.right(), fm.height() + 2)

    def minimumSizeHint(self) -> QtCore.QSize:  # noqa: N802
        return QtCore.QSize(20, self.sizeHint().height())

    def _fit(self) -> None:
        self._label.setText(self._label.fontMetrics().elidedText(
            self._full, self._mode, max(0, self.contentsRect().width())))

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


class Panel(QtWidgets.QFrame):
    """A sheet of glass: see-through, a hairline edge, and light caught along the top. "bare": only there to hold
    things together, until a file is held over it."""

    def __init__(self, kind: str = "panel", radius: int = 22, parent=None) -> None:
        super().__init__(parent)
        self.kind, self.radius = kind, radius
        self.lit = False                         # a file is held over the window

    def set_lit(self, on: bool) -> None:
        self.lit = on
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if self.kind != "bare" or self.lit:
            self._sheet(QtGui.QPainter(self), event.rect())

    def _sheet(self, p: QtGui.QPainter, area: QtCore.QRect) -> None:
        r = QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.kind == "hero":
            fill = QtGui.QLinearGradient(0, 0, 0, r.height())
            fill.setColorAt(0, QtGui.QColor(C["hero_top"]))
            fill.setColorAt(1, QtGui.QColor(C["hero_low"]))
            fill = QtGui.QBrush(fill)
        else:
            fill = QtGui.QBrush(QtGui.QColor(C["panel"] if self.kind != "bare" else "transparent"))
        m = self.radius
        if self.rect().adjusted(m, 2, -m, -2).contains(area):              # the waveform's needle has moved:
            p.fillRect(area, fill)                                         # no edges here
            return
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setBrush(fill)
        p.setPen(QtGui.QPen(QtGui.QColor(C["accent"]), 1.5) if self.lit else QtGui.QColor(C["edge"]))
        p.drawRoundedRect(r, self.radius, self.radius)
        if not self.lit:
            rim = QtGui.QLinearGradient(r.left() + self.radius, 0, r.right() - self.radius, 0)
            bright, none = QtGui.QColor(C["rim"]), QtGui.QColor(C["rim"])
            none.setAlpha(0)
            for at, color in ((0, none), (0.3, bright), (0.7, bright), (1, none)):
                rim.setColorAt(at, color)
            p.setPen(QtGui.QPen(QtGui.QBrush(rim), 1))
            p.drawLine(QtCore.QPointF(r.left() + self.radius, 0.5), QtCore.QPointF(r.right() - self.radius, 0.5))


class SidePanel(QtWidgets.QFrame):
    """The album's side of the window: a slightly deeper glass, down the whole height."""

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        window = self.window()
        if window.testAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground) and not window.isMaximized():
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)     # the window draws round corners itself
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["side"]))
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, 12, -0.5), 12, 12)
        else:
            p.fillRect(self.rect(), QtGui.QColor(C["side"]))
        p.fillRect(self.width() - 1, 0, 1, self.height(), QtGui.QColor(C["edge"]))


class Emblem(QtWidgets.QWidget):
    """A small drawn sound wave for the first screen."""

    HEIGHTS = (0.22, 0.42, 0.7, 0.45, 0.85, 1.0, 0.62, 0.8, 0.5, 0.34, 0.2)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(97, 44)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(played_brush(self.width()))
        for i, v in enumerate(self.HEIGHTS):
            h = v * self.height()
            p.drawRoundedRect(QtCore.QRectF(i * 9.2, (self.height() - h) / 2, 5, h), 2.5, 2.5)


def played_brush(width: float) -> QtGui.QBrush:
    """The accent, running into its second colour from left to right."""
    g = QtGui.QLinearGradient(0, 0, max(1.0, width), 0)
    g.setColorAt(0, QtGui.QColor(C["accent_far"]))
    g.setColorAt(1, QtGui.QColor(C["accent"]))
    return QtGui.QBrush(g)


class PlayButton(QtWidgets.QAbstractButton):
    """Round play/pause button, with a thin ring of glass around it."""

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
        p.scale(self._k, self._k)
        c = QtCore.QPointF(34, 34)
        over = self.isEnabled() and self.underMouse()
        halo = QtGui.QColor(C["accent"] if self.playing or over else C["text"])
        halo.setAlphaF(0.30 if over else 0.22 if self.playing else 0.10)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(halo)
        if not C["plain"] or over:
            p.drawEllipse(c, 33.5, 33.5)
        size = 27.5 if self.isDown() else 29
        p.setBrush(QtGui.QColor(C["play"] if self.isEnabled() else C["off"]))
        p.drawEllipse(c, size, size)
        ink = QtGui.QColor(C["play_ink"])
        p.setBrush(ink)
        if self.playing:
            for dx in (-8, 2.5):
                p.drawRoundedRect(QtCore.QRectF(c.x() + dx, c.y() - 10, 5.5, 20), 2, 2)
        else:                                        # a little to the right, or it looks off centre
            p.setPen(QtGui.QPen(ink, 3, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap,
                                QtCore.Qt.PenJoinStyle.RoundJoin))
            p.drawPolygon(QtGui.QPolygonF([
                QtCore.QPointF(c.x() - 5.5, c.y() - 9), QtCore.QPointF(c.x() - 5.5, c.y() + 9),
                QtCore.QPointF(c.x() + 9.5, c.y())]))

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
            p.setBrush(QtGui.QColor(C["hover"]))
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
    "folder": '<path d="M3 18V7a2 2 0 0 1 2-2h4l2.5 2.5H19a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "sun": '<path d="M12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8zM12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4'
           'M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4"/>',
    "moon": '<path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z"/>',
    "settings": '<path d="M10.46 5.58L10.78 2.88L13.22 2.88L13.54 5.58L15.45 6.37L17.58 4.69L19.31 6.42L17.63 8.55L18.4'
                '2 10.46L21.12 10.78L21.12 13.22L18.42 13.54L17.63 15.45L19.31 17.58L17.58 19.31L15.45 17.63L'
                '13.54 18.42L13.22 21.12L10.78 21.12L10.46 18.42L8.55 17.63L6.42 19.31L4.69 17.58L6.37 15.45L'
                '5.58 13.54L2.88 13.22L2.88 10.78L5.58 10.46L6.37 8.55L4.69 6.42L6.42 4.69L8.55 6.37z"/>'
                '<path d="M12 9.2a2.8 2.8 0 1 0 0 5.6a2.8 2.8 0 0 0 0-5.6z"/>',
    "heart": '<path d="M12 20.3C7 16.4 3.2 13.1 3.2 9.2A4.7 4.7 0 0 1 7.9 4.5c1.7 0 3.2.9 4.1 2.3'
             '.9-1.4 2.4-2.3 4.1-2.3A4.7 4.7 0 0 1 20.8 9.2c0 3.9-3.8 7.2-8.8 11.1z"/>',
    "lyrics": '<path d="M4 6h16M4 11h11M4 16h16M4 21h8"/>',
    "more": '<path d="M5.5 12h.01M12 12h.01M18.5 12h.01" stroke-width="3"/>',
    "song": '<path d="M9 18V6l11-2.500v12M9 18a2.700 2.700 0 1 1-5.400 0a2.700 2.700 0 0 1 5.400 0zM20 15.500a2.700 2.700 0 1 1-5.400 0a2.700 2.700 0 0 1 5.400 0z"/>',
    "search": '<path d="M10.500 4a6.500 6.500 0 1 0 0 13a6.500 6.500 0 0 0 0-13zM15.300 15.300L20.500 20.500"/>',
    "down": '<path d="M6.5 9.5l5.5 5.5 5.5-5.5"/>',
    "update": '<path d="M12 4v11M7 10.5l5 5 5-5M5.5 20h13"/>',
    "tick": '<path d="M5.5 12.5l4.5 4.500 8.500-9.500"/>',
    "chevron": '<path d="M9 5.5l6.5 6.5L9 18.5"/>',
    "win_min": '<path d="M4 12h16"/>',
    "win_max": '<path d="M7 5h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z"/>',
    "win_restore": '<path d="M6 8.5h8A1.5 1.5 0 0 1 15.500 10v8A1.5 1.5 0 0 1 14 19.500H6A1.5 1.5 0 0 1 4.500 18v-8'
                   'A1.5 1.5 0 0 1 6 8.500zM8.500 5H17a2.500 2.500 0 0 1 2.500 2.500V16"/>',
    "win_close": '<path d="M5 5l14 14M19 5L5 19"/>',
}


_icon_pictures: dict[tuple, QtGui.QPixmap] = {}


def draw_icon(p: QtGui.QPainter, name: str, color: str, at: QtCore.QRectF, weight: float = 1.8,
              full: bool = False) -> None:
    """Drawn once for a size, colour and place between two pixels; after that only copied."""
    dpr = p.device().devicePixelRatioF()
    at = p.transform().mapRect(at)                   # only ever moved, never turned
    x, y = int(at.x() * dpr) / dpr, int(at.y() * dpr) / dpr
    inside = QtCore.QRectF(at.x() - x, at.y() - y, at.width(), at.height())
    key = (name, color, weight, full, dpr, *(round(v, 3) for v in inside.getRect()))
    picture = _icon_pictures.get(key)
    if picture is None:
        if len(_icon_pictures) > 400:
            _icon_pictures.clear()
        side = QtCore.QSize(int((inside.right() + 1) * dpr) + 1, int((inside.bottom() + 1) * dpr) + 1)
        picture = _icon_pictures[key] = QtGui.QPixmap(side)
        picture.setDevicePixelRatio(dpr)
        picture.fill(QtCore.Qt.GlobalColor.transparent)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="{color if full else "none"}" '
               f'stroke="{color}" stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round">'
               f'{_ICONS[name]}</g></svg>')
        q = QtGui.QPainter(picture)
        QtSvg.QSvgRenderer(QtCore.QByteArray(svg.encode())).render(q, inside)
        q.end()
    p.save()
    p.resetTransform()
    p.drawPixmap(QtCore.QPointF(x, y), picture)
    p.restore()


class IconButton(QtWidgets.QAbstractButton):
    """A quiet round button with a line icon. Checked: in the accent colour, with a dot below, or filled."""

    def __init__(self, icon: str, name: str, size: int = 36, parent=None, fills: bool = False) -> None:
        super().__init__(parent)
        self._fills = fills
        self._icon = icon
        self._on = False
        self._ring = False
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

    def focusInEvent(self, e) -> None:  # noqa: N802
        # The ring is for people using the keyboard, not for a window that has just opened.
        self._ring = e.reason() in (QtCore.Qt.FocusReason.TabFocusReason, QtCore.Qt.FocusReason.BacktabFocusReason)
        super().focusInEvent(e)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        w = self.width()
        ring = self.hasFocus() and self._ring
        if self.underMouse() or ring:
            p.setPen(QtGui.QPen(QtGui.QColor(C["accent"]), 2) if ring else QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["hover"]))
            p.drawEllipse(self.rect().adjusted(1, 1, -2, -2))
        color = C["accent"] if self._on else C["text"] if self.underMouse() else C["muted"]
        side = round(w * 0.56)
        draw_icon(p, self._icon, color, QtCore.QRectF((w - side) / 2, (w - side) / 2, side, side),
                  full=self._on and self._fills)
        if self._on and not self._fills:
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(C["accent"]))
            p.drawEllipse(QtCore.QPointF(w / 2, w - 3.5), 1.8, 1.8)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self.click()
            return
        super().keyPressEvent(e)


class MoreButton(QtWidgets.QAbstractButton):
    """A line of text with a small arrow that turns down when it is open."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.setText(text)
        self.setCheckable(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(text)

    def sizeHint(self) -> QtCore.QSize:  # noqa: N802
        self.ensurePolished()
        return QtCore.QSize(self.fontMetrics().horizontalAdvance(self.text()) + 26, 26)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        color = C["text"] if self.underMouse() or self.hasFocus() else C["muted"]
        p.save()
        p.translate(8, self.height() / 2)
        p.rotate(90 if self.isChecked() else 0)
        draw_icon(p, "chevron", color, QtCore.QRectF(-7, -7, 14, 14), 2.2)
        p.restore()
        p.setPen(QtGui.QColor(color))
        p.drawText(self.rect().adjusted(22, 0, 0, 0), QtCore.Qt.AlignmentFlag.AlignVCenter, self.text())

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()


class Slider(QtWidgets.QSlider):
    """A groove, its filled part and a knob. A press jumps there; `rest` is where the control does
    nothing, shown by a small mark. `middle`: fill from that mark instead of from the left."""

    KNOB = 8.0

    def __init__(self, rest: int | None = None, middle: bool = False) -> None:
        super().__init__(QtCore.Qt.Orientation.Horizontal)
        self.rest, self.middle = rest, middle
        self.setMinimumHeight(28)
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)

    def _x(self, value: int) -> float:
        span = max(1, self.maximum() - self.minimum())
        return self.KNOB + (value - self.minimum()) / span * (self.width() - 2 * self.KNOB)

    def _go(self, x: float) -> None:
        f = (x - self.KNOB) / max(1.0, self.width() - 2 * self.KNOB)
        self.setValue(self.minimum() + round(min(max(f, 0.0), 1.0) * (self.maximum() - self.minimum())))

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._go(e.position().x())

    def mouseMoveEvent(self, e) -> None:  # noqa: N802
        if self.isSliderDown():
            self._go(e.position().x())

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        self.setSliderDown(False)
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        cy, w, x = self.height() / 2, self.width(), self._x(self.value())
        groove = QtCore.QRectF(0, cy - 3, w, 6)
        p.setBrush(QtGui.QColor(C["groove"]))
        p.drawRoundedRect(groove, 3, 3)
        start = self._x(self.rest) if self.middle and self.rest is not None else 0.0
        p.setBrush(played_brush(x))
        p.drawRoundedRect(QtCore.QRectF(min(start, x), cy - 3, max(6.0, abs(x - start)), 6), 3, 3)
        if self.rest is not None and abs(self._x(self.rest) - x) > self.KNOB + 2:
            p.setBrush(QtGui.QColor(C["text"]))
            p.drawEllipse(QtCore.QPointF(self._x(self.rest), cy), 1.5, 1.5)
        if self.isSliderDown() or self.underMouse() or self.hasFocus():
            halo = QtGui.QColor(C["accent"])
            halo.setAlphaF(0.32 if self.isSliderDown() else 0.22)
            p.setBrush(halo)
            p.drawEllipse(QtCore.QPointF(x, cy), 13, 13)
        p.setBrush(QtGui.QColor(0, 0, 0, 40))                         # a hint of shadow under the knob
        p.drawEllipse(QtCore.QPointF(x, cy + 1), self.KNOB + 0.5, self.KNOB + 0.5)
        p.setBrush(QtGui.QColor("#FFFFFF" if C["light"] else C["text"]))
        p.setPen(QtGui.QPen(QtGui.QColor(C["accent"]), 2) if C["light"] else QtCore.Qt.PenStyle.NoPen)
        p.drawEllipse(QtCore.QPointF(x, cy), self.KNOB - 0.5, self.KNOB - 0.5)


def soft_menu(menu: QtWidgets.QMenu) -> QtWidgets.QMenu:
    """Round corners without a square behind them."""
    menu.setWindowFlags(menu.windowFlags() | QtCore.Qt.WindowType.FramelessWindowHint
                        | QtCore.Qt.WindowType.NoDropShadowWindowHint)
    menu.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
    return menu


class VolumeButton(IconButton):
    """Volume: scroll over it, or click for a slider."""

    changed = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__("volume", "Volume", parent=parent)
        self._menu = soft_menu(QtWidgets.QMenu(self))
        box = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(box)
        lay.setContentsMargins(12, 8, 12, 8)
        self.slider = Slider()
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
    """The album list. Keeps only the keys that move through it, so Space still plays/pauses. The heart at
    the right end of a row is a button of its own."""

    heart = QtCore.Signal(int)
    HEART = 34                                   # width of that button

    MINE = {QtCore.Qt.Key.Key_Up, QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Home, QtCore.Qt.Key.Key_End,
            QtCore.Qt.Key.Key_PageUp, QtCore.Qt.Key.Key_PageDown, QtCore.Qt.Key.Key_Return,
            QtCore.Qt.Key.Key_Enter}

    def _heart_at(self, e) -> int:
        """The row whose heart is under the mouse, or -1."""
        at = e.position().toPoint()
        return self.indexAt(at).row() if at.x() >= self.viewport().width() - self.HEART else -1

    def mousePressEvent(self, e) -> None:  # noqa: N802
        row = self._heart_at(e) if e.button() == QtCore.Qt.MouseButton.LeftButton else -1
        if row >= 0:
            self.heart.emit(row)
        else:
            super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        self.mousePressEvent(e) if self._heart_at(e) >= 0 else super().mouseDoubleClickEvent(e)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in self.MINE:
            super().keyPressEvent(e)
        else:
            e.ignore()


def loudness(audio, buckets: int = 480) -> np.ndarray:
    """How loud each part of the song is, 0 to 1. Part by part: working on a whole song at once takes
    more memory than the song."""
    size = audio.shape[1] // buckets
    if not size:
        return np.zeros(0)
    out = np.empty(buckets, np.float32)
    for i in range(buckets):
        level = np.abs(part(audio, i * size, (i + 1) * size)).max(axis=0)
        out[i] = np.sqrt(np.square(level, out=level).mean())
    return out / (out.max() or 1.0)


class Waveform(QtWidgets.QWidget):
    """Song overview with a playhead. Click or drag to jump."""

    seek = QtCore.Signal(float)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(88)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._peaks = np.zeros(0)
        self._fraction = 0.0
        self._bands: list[tuple[float, float, str]] = []   # (start, end) as fractions, colour
        self._drawn: tuple | None = None                   # (what for, bars to come, bars played)
        self.setAccessibleName("Song position")

    def set_bands(self, bands: list[tuple[float, float, str]]) -> None:
        if bands != self._bands:                                     # asked on every step of a slider
            self._bands, self._drawn = bands, None
            self.update()

    def set_peaks(self, peaks: np.ndarray) -> None:
        """What loudness() found."""
        self._peaks = peaks
        self._drawn = None
        self.update()

    def _head(self, fraction: float) -> int:
        """The needle's place, in the screen's own pixels."""
        return round(fraction * self.width() * self.devicePixelRatioF())

    def set_fraction(self, f: float) -> None:
        old, new = self._head(self._fraction), self._head(f)
        if old == new:
            return
        self._fraction = f
        dpr = self.devicePixelRatioF()                               # only the strip it moved over
        left, right = int(min(old, new) / dpr) - 3, int(max(old, new) / dpr) + 4
        self.update(left, 0, right - left, self.height())

    def _draw(self) -> tuple[QtGui.QPixmap, QtGui.QPixmap]:
        """The whole wave twice, still to come and played. While the song plays these are only copied."""
        w, h, dpr = self.width(), self.height(), self.devicePixelRatioF()
        # As many bars as fit, each as loud as the loudest part it stands for.
        n = max(1, min(len(self._peaks), int(w / 4.6)))
        edges = np.linspace(0, len(self._peaks), n + 1).astype(int)
        levels = np.maximum.reduceat(self._peaks, edges[:-1])
        step, bar = w / n, 2.6
        bars = []
        for i, v in enumerate(levels):
            bh = max(3.0, (0.08 + 0.92 * float(v) ** 1.25) * h)
            bars.append(QtCore.QRectF(i * step + (step - bar) / 2, (h - bh) / 2, bar, bh))
        pictures = []
        for brush in (QtGui.QColor(C["wave_rest"]), played_brush(w)):
            picture = QtGui.QPixmap(self.size() * dpr)
            picture.setDevicePixelRatio(dpr)
            picture.fill(QtCore.Qt.GlobalColor.transparent)
            p = QtGui.QPainter(picture)
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            for f0, f1, color in self._bands:
                c = QtGui.QColor(color)
                c.setAlpha(38)
                p.setBrush(c)
                p.drawRoundedRect(QtCore.QRectF(f0 * w, 0, max(2.0, (f1 - f0) * w), h), 6, 6)
            p.setBrush(brush)
            for r in bars:                                           # one by one: far quicker than as one shape
                p.drawRoundedRect(r, bar / 2, bar / 2)
            p.end()
            pictures.append(picture)
        return pictures[0], pictures[1]

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        w, h, dpr = self.width(), self.height(), self.devicePixelRatioF()
        if not len(self._peaks):
            p.fillRect(QtCore.QRectF(0, h / 2 - 1, w, 2), QtGui.QColor(C["groove"]))
            return
        key = (self.size(), dpr, C["key"])
        if self._drawn is None or self._drawn[0] != key:
            self._drawn = (key, *self._draw())
        head = self._head(self._fraction)
        for picture, left, right in ((self._drawn[2], 0, head), (self._drawn[1], head, self._drawn[1].width())):
            if right > left:
                p.drawPixmap(QtCore.QRectF(left / dpr, 0, (right - left) / dpr, h), picture,
                             QtCore.QRectF(left, 0, right - left, picture.height()))
        if self._fraction > 0:
            p.fillRect(QtCore.QRectF(min(max(head / dpr - 1, 0), w - 2), 0, 2, h), QtGui.QColor(C["text"]))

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

    def __init__(self, label: str, lo: float, hi: float, step: float, fmt, rest: float | None = None,
                 middle: bool = False) -> None:
        super().__init__()
        self._lo, self._step, self._fmt = lo, step, fmt
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 2, 0, 2)
        lay.setSpacing(14)
        name = QtWidgets.QLabel(label)
        name.setFixedWidth(60)
        self.slider = Slider(None if rest is None else round((rest - lo) / step), middle)
        self.slider.setRange(0, round((hi - lo) / step))
        self.slider.setAccessibleName(label)
        self.slider.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.value = QtWidgets.QLabel()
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
    """Wraps children onto new lines (for the preset chips). middle: each line in the middle."""

    def __init__(self, parent=None, spacing: int = 8, middle: bool = False) -> None:
        super().__init__(parent)
        self._middle = middle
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
        lines: list[list] = [[]]
        x = 0
        for it in self._items:
            if it.isEmpty():                                 # hidden
                continue
            wide = it.sizeHint().width()
            if lines[-1] and x + wide > rect.width():
                lines.append([])
                x = 0
            lines[-1].append(it)
            x += wide + self._spacing
        y = rect.y()
        for line in lines:
            hints = [it.sizeHint() for it in line]
            high = max((h.height() for h in hints), default=0)
            x = rect.x()
            if self._middle:
                x += max(0, rect.width() - sum(h.width() + self._spacing for h in hints) + self._spacing) // 2
            for it, hint in zip(line, hints):
                if not dry:
                    it.setGeometry(QtCore.QRect(QtCore.QPoint(x, y + (high - hint.height()) // 2), hint))
                x += hint.width() + self._spacing
            y += high + self._spacing
        return y - self._spacing - rect.y()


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
        self.setVisible(bool(self.moments))                  # nothing to show: no empty row either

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
