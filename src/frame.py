"""The window's edge: no title bar, so the app reaches the top, and the glass it is made of.

Windows keeps everything it does with a normal window (shadow, resizing, snapping, the snap menu on the
maximise button). Elsewhere the window has no frame at all and Qt does the moving and resizing.
"""

from __future__ import annotations

import sys

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from . import scenes
from .desktop import desktop
from .widgets import C, IconButton, draw_icon, plain, set_role

STRIP = 44                       # height of the strip at the top that moves the window
FADE = 240                               # milliseconds from one song's picture to the next
EDGE = 5                         # how close to the edge resizing starts
Flag = QtCore.Qt.WindowType


def _native() -> bool:
    return sys.platform == "win32" and QtGui.QGuiApplication.platformName() == "windows"


def _unplaced() -> bool:
    """On Wayland a window never learns where on the screen it is."""
    return QtGui.QGuiApplication.platformName() == "wayland"


if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _user, _dwm = ctypes.WinDLL("user32"), ctypes.WinDLL("dwmapi")
    _user.MonitorFromWindow.restype = wintypes.HANDLE
    _user.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    _user.GetMonitorInfoW.argtypes = (wintypes.HANDLE, ctypes.c_void_p)
    _user.ScreenToClient.argtypes = (wintypes.HWND, ctypes.c_void_p)
    _user.GetClientRect.argtypes = (wintypes.HWND, ctypes.c_void_p)
    for _f in (_user.IsZoomed, _user.GetDpiForWindow):
        _f.argtypes = (wintypes.HWND,)
    _dwm.DwmSetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)

    class _Monitor(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("all", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    class _Track(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("window", wintypes.HWND),
                    ("hover", wintypes.DWORD)]


    NCCALCSIZE, NCHITTEST, NCMOUSEMOVE, NCLDOWN, NCLUP, NCLDOUBLE, NCLEAVE = (
        0x83, 0x84, 0xA0, 0xA1, 0xA2, 0xA3, 0x2A2)
    SETTINGCHANGE = 0x1A
    CAPTION, MAXBUTTON, TOP, TOPLEFT, TOPRIGHT = 2, 9, 12, 13, 14


def title_bar_dark(window: QtWidgets.QWidget, dark: bool) -> None:
    """Match a normal title bar (the dialogs') to the theme; Windows follows its own setting otherwise."""
    if _native():
        value = ctypes.c_int(dark)
        _dwm.DwmSetWindowAttribute(int(window.winId()), 20, ctypes.byref(value), 4)


class _Button(IconButton):
    """Minimise, maximise or close: flat, as wide as Windows' own."""

    def __init__(self, icon: str, name: str) -> None:
        super().__init__(icon, name)
        self.setFixedSize(46, STRIP)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
        self.lit = False                     # hovered, as Windows sees it (the maximise button)

    def set_lit(self, on: bool) -> None:
        if on != self.lit:
            self.lit = on
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        over = self.lit or self.underMouse()
        closing = over and self._icon == "win_close"
        if over:
            p.fillRect(self.rect(), QtGui.QColor("#d13b45" if closing else C["hover"]))
        color = "#ffffff" if closing else C["text"] if over else C["muted"]
        draw_icon(p, self._icon, color, QtCore.QRectF((self.width() - 16) / 2, (self.height() - 16) / 2, 16, 16), 1.5)


class WindowButtons(QtWidgets.QWidget):
    def __init__(self, window: QtWidgets.QWidget) -> None:
        super().__init__()
        self._window = window
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.min_btn = _Button("win_min", "Minimise")
        self.max_btn = _Button("win_max", "Maximise")
        self.close_btn = _Button("win_close", "Close")
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(self.toggle_max)
        self.close_btn.clicked.connect(window.close)
        for b in (self.min_btn, self.max_btn, self.close_btn):
            lay.addWidget(b)

    def toggle_max(self) -> None:
        self._window.showNormal() if self._window.isMaximized() else self._window.showMaximized()

    def sync(self) -> None:
        big = self._window.isMaximized()
        self.max_btn.set_state("win_restore" if big else "win_max", "Restore" if big else "Maximise")


class _Strip(QtWidgets.QWidget):
    """The top of a small window: its title, and a close button. Drag it to move the window."""

    ROUND = 12

    def __init__(self, dialog: QtWidgets.QDialog) -> None:
        super().__init__()
        self._dialog = dialog
        self.setFixedHeight(STRIP)
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(STRIP + 4, 0, 4, 0)              # as much on both sides: the title is in the middle
        self.title = set_role(plain(dialog.windowTitle()), "role", "album")
        self.title.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.close_btn = IconButton("close", "Close", STRIP)
        self.close_btn.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self.close_btn.clicked.connect(dialog.reject)
        row.addWidget(self.title, 1)
        row.addWidget(self.close_btn)
        dialog.windowTitleChanged.connect(self.title.setText)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)          # round corners
        dialog.installEventFilter(self)

    def eventFilter(self, dialog, event) -> bool:  # noqa: N802
        if event.type() != QtCore.QEvent.Type.Paint or dialog is not self._dialog:
            return False
        p = QtGui.QPainter(dialog)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setBrush(QtGui.QColor(C["bg"]))
        p.setPen(QtGui.QColor(C["line"]))
        p.drawRoundedRect(QtCore.QRectF(dialog.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self.ROUND, self.ROUND)
        return True

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == QtCore.Qt.MouseButton.LeftButton:
            self._dialog.windowHandle().startSystemMove()


def keep_small(dialog: QtWidgets.QDialog) -> None:
    """A dialog that is as large as what is in its layout, with only a close button. With only the width fixed,
    GNOME opens a dialog with its top in the middle of the window, and its buttons end up below the screen.
    The title bar that Qt draws there offers to maximise it whatever we say, so elsewhere than on Windows it
    gets a strip of ours."""
    lay = dialog.layout()
    lay.setSizeConstraint(QtWidgets.QLayout.SizeConstraint.SetFixedSize)
    if sys.platform != "win32":
        dialog.setWindowFlags(Flag.Dialog | Flag.FramelessWindowHint)
        lay.setMenuBar(_Strip(dialog))                          # above what is in the layout, outside its margins


class _Grip(QtWidgets.QWidget):
    """An invisible edge to resize by, where the system gives the window none."""

    def __init__(self, window: QtWidgets.QWidget, edges) -> None:
        super().__init__(window)
        self.edges = edges
        E, S = QtCore.Qt.Edge, QtCore.Qt.CursorShape
        both = bool(edges & (E.LeftEdge | E.RightEdge)) and bool(edges & (E.TopEdge | E.BottomEdge))
        slash = edges in (E.TopEdge | E.RightEdge, E.BottomEdge | E.LeftEdge)
        self.setCursor((S.SizeBDiagCursor if slash else S.SizeFDiagCursor) if both
                       else S.SizeHorCursor if edges & (E.LeftEdge | E.RightEdge) else S.SizeVerCursor)

    def place(self) -> None:
        E, w, h, g = QtCore.Qt.Edge, self.window().width(), self.window().height(), EDGE
        x, width = (0, g) if self.edges & E.LeftEdge else (w - g, g) if self.edges & E.RightEdge else (g, w - 2 * g)
        y, height = (0, g) if self.edges & E.TopEdge else (h - g, g) if self.edges & E.BottomEdge else (g, h - 2 * g)
        self.setGeometry(x, y, width, height)

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if e.button() == QtCore.Qt.MouseButton.LeftButton:
            self.window().windowHandle().startSystemResize(self.edges)


class GlassWindow:
    """Mixed into a top-level widget. Call set_up_glass() before the window is shown."""

    buttons: WindowButtons | None = None
    strip = STRIP
    _resizable = False
    _grips: tuple = ()
    _wash: tuple | None = None               # (what for, tint and light)
    _ground: tuple | None = None             # (what for, the finished background)
    _finished: tuple | None = None              # (what for, with what lies on it: see layer)
    _old: QtGui.QPixmap | None = None     # what was shown before, while it makes way
    _old_left = 0.0                              # how much of that is still seen
    _look_again: QtCore.QTimer | None = None
    _scene: scenes.Scene | None = None

    def set_up_glass(self, resizable: bool = True) -> None:
        self._resizable = resizable              # first of all: Windows asks while the window is made
        self._follow = QtCore.QTimer(self, singleShot=True, interval=30)     # not on every step of a move
        self._follow.timeout.connect(self.update)
        desktop.changed.connect(self.update)
        self._look_again = QtCore.QTimer(self, singleShot=True, interval=500)
        self._look_again.timeout.connect(desktop.look)
        if not _native():
            self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)     # round corners
            self.setWindowFlag(Flag.FramelessWindowHint)
            if resizable:
                E = QtCore.Qt.Edge
                self._grips = tuple(_Grip(self, e) for e in (
                    E.TopEdge, E.BottomEdge, E.LeftEdge, E.RightEdge, E.TopEdge | E.LeftEdge,
                    E.TopEdge | E.RightEdge, E.BottomEdge | E.LeftEdge, E.BottomEdge | E.RightEdge))
            return
        # Tell Qt that the space of the title bar is ours, or it would add its height to every size. The
        # edges to resize by stay the system's (see _client_area); a window without them has all of it.
        # It only reads this when it makes the window: make it, measure, and make it again.
        self.create()
        handle = self.windowHandle()
        m = handle.frameMargins()
        if m.top():
            k = -handle.devicePixelRatio()
            handle.setProperty("_q_windowsCustomMargins", QtCore.QMargins(
                *(round(k * side) for side in ((0, m.top(), 0, 0) if resizable
                                               else (m.left(), m.top(), m.right(), m.bottom())))))
            handle.destroy()
            handle.create()

    def dress(self, dark: bool) -> None:
        """Whenever the window is shown or the theme changes."""
        if _native():
            h = int(self.windowHandle().winId())
            for what, value in ((20, dark), (33, 2)):           # dark edge, round corners
                number = ctypes.c_int(value)
                _dwm.DwmSetWindowAttribute(h, what, ctypes.byref(number), 4)
        desktop.look()
        self.update()

    # --- background --------------------------------------------------------------------------
    def moveEvent(self, event) -> None:  # noqa: N802
        super().moveEvent(event)
        if desktop.image(False) is not None and not self._follow.isActive():
            self._follow.start()

    def paint_glass(self, event) -> None:
        """The blurred desktop, where the window stands on it, under a tint and a soft light. Made once
        for a place and size, then only copied: it costs next to nothing while a song plays."""
        dpr, screen = self.devicePixelRatioF(), self.screen().geometry()
        if C["scene"]:
            self._paint_scene(event, dpr, screen.size())
            return
        behind = desktop.image(C["light"]) if not C["plain"] else None        # black and white are just that
        at = self._corner(screen) if behind is not None else QtCore.QPoint()
        look = (self.size(), dpr, behind is not None, C["key"])
        key = (*look, at, screen, behind.cacheKey() if behind is not None else 0)
        if self._ground is None or self._ground[0] != key:
            if self._wash is None or self._wash[0] != look:
                self._wash = (look, wash(self.size(), dpr, behind is not None))
            ground = self._wash[1]
            if behind is not None:
                ground = QtGui.QPixmap(self._wash[1].size())
                ground.fill(QtGui.QColor(C["canvas_low"]))      # for a part far outside the screen
                g = QtGui.QPainter(ground)
                g.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
                g.drawImage(QtCore.QRectF(ground.rect()), behind,
                            desktop.part(QtCore.QRectF(at, QtCore.QSizeF(self.size())), screen))
                g.drawPixmap(0, 0, self._wash[1])
                g.end()
            self._ground = (key, ground)
            if behind is not None and _unplaced():           # it won't be needed for another place
                self._wash = None
        self._put(event, dpr)

    def _corner(self, screen: QtCore.QRect) -> QtCore.QPoint:
        """The window's corner on the desktop. Wayland keeps that to itself: then as if it were in the middle."""
        if _unplaced():
            return screen.center() - self.rect().center()
        return self.mapToGlobal(QtCore.QPoint(0, 0))

    def _paint_scene(self, event, dpr: float, screen: QtCore.QSize) -> None:
        """A theme's own picture instead of the desktop, made once for the whole screen, and what moves on it."""
        key = (C["key"], dpr, screen.expandedTo(self.size()))
        if self._ground is None or self._ground[0] != key:
            self._ground = (key, QtGui.QPixmap.fromImage(scenes.backdrop(C["scene"], key[2], dpr, C)))
            self._ground[1].setDevicePixelRatio(1)
        p = self._put(event, dpr)
        if self._scene is not None and self._scene.key == C["key"]:
            region = event.region()
            for card in self.cards():
                region -= card
            if not region.isEmpty():
                p.setClipRegion(region)
                self._scene.paint(p, region, dpr)

    def cards(self) -> list[QtCore.QRect]:
        """What lies on the window: nothing moves behind it."""
        return []

    def layer(self, dpr: float) -> tuple[tuple, QtGui.QPixmap] | None:
        """A picture on the background, as large as the window, and what it was made for."""
        return None

    def change_softly(self) -> None:
        """What layer() gives is about to be another one: let the old one fade."""
        if self._finished is None or not self.isVisible():
            return
        self._old = self._finished[1]
        if self._fading is None:
            self._fading = QtCore.QVariantAnimation(self, startValue=1.0, endValue=0.0, duration=FADE)
            self._fading.valueChanged.connect(self._fade)
        self._fading.stop()
        self._fading.start()

    _fading: QtCore.QVariantAnimation | None = None

    def _fade(self, left: float) -> None:
        self._old_left = left
        if not left:
            self._old = None
        self.update()

    def _put(self, event, dpr: float) -> QtGui.QPainter:
        """The finished background."""
        over = self.layer(dpr)
        if over is None:
            self._finished = self._ground
        elif self._finished is None or self._finished[0] != (self._ground[0], over[0]):
            whole = self._ground[1].copy(QtCore.QRect(QtCore.QPoint(0, 0), self.size() * dpr))
            g = QtGui.QPainter(whole)
            g.drawPixmap(0, 0, over[1])
            g.end()
            self._finished = ((self._ground[0], over[0]), whole)
        p = self._copy(QtGui.QPainter(self), event, dpr, self._finished[1])
        if self._old is not None and self._old_left > 0:
            if self._old.size() == self._finished[1].size():
                p.setOpacity(self._old_left)
                self._copy(p, event, dpr, self._old)
                p.setOpacity(1.0)
        return p

    def _copy(self, p: QtGui.QPainter, event, dpr: float, picture: QtGui.QPixmap) -> QtGui.QPainter:
        if not _native() and not self.isMaximized():            # no system frame: our own corners
            p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
            brush = QtGui.QBrush(picture)
            brush.setTransform(QtGui.QTransform.fromScale(1 / dpr, 1 / dpr))     # it is in the screen's own pixels
            p.setBrush(brush)
            p.setPen(QtGui.QPen(QtGui.QColor(C["edge"]), 1))
            p.drawRoundedRect(QtCore.QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)
            return p
        if C["scene"]:                                          # many small spots: one copy, that Qt keeps to them
            p.save()
            p.scale(1 / dpr, 1 / dpr)
            p.drawPixmap(0, 0, picture)
            p.restore()
            return p
        area = QtCore.QRectF(event.rect())
        p.drawPixmap(area, picture, QtCore.QRectF(area.topLeft() * dpr, area.size() * dpr))
        return p

    def place_grips(self) -> None:
        for g in self._grips:
            g.place()
            g.setVisible(not self.isMaximized())
            g.raise_()

    # --- moving ------------------------------------------------------------------------------
    def _is_empty(self, pos: QtCore.QPoint) -> bool:
        """Is this a spot to move the window by, and not a control or something with a tooltip?"""
        w = self.childAt(pos)
        while w is not None and w is not self:
            if isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QAbstractSlider, QtWidgets.QAbstractItemView,
                              QtWidgets.QLineEdit)) or w.toolTip():
                return False
            w = w.parentWidget()
        return True

    def mousePressEvent(self, e) -> None:  # noqa: N802
        if (not _native() and e.button() == QtCore.Qt.MouseButton.LeftButton
                and e.position().y() < self.strip and self.windowHandle() is not None):
            self.windowHandle().startSystemMove()
            return
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e) -> None:  # noqa: N802
        if not _native() and self.buttons is not None and e.position().y() < self.strip:
            self.buttons.toggle_max()
            return
        super().mouseDoubleClickEvent(e)

    # --- Windows' own messages ---------------------------------------------------------------
    def nativeEvent(self, kind, message):  # noqa: N802
        if sys.platform == "win32" and kind == b"windows_generic_MSG":
            m = wintypes.MSG.from_address(int(message))
            answer = None
            if m.message == NCCALCSIZE and m.wParam:
                answer = self._client_area(m)
            elif m.message == NCHITTEST:
                answer = self._what_is_at(m)
            elif m.message == SETTINGCHANGE and self._look_again is not None:
                self._look_again.start()                        # perhaps another wallpaper
            elif self.buttons is not None and m.message in (NCMOUSEMOVE, NCLDOWN, NCLUP, NCLDOUBLE, NCLEAVE):
                answer = self._maximise_button(m)
            if answer is not None:
                return True, answer
        return super().nativeEvent(kind, message)

    def _client_area(self, m) -> int | None:
        """The app gets the whole window but the invisible resize edges at the sides and the bottom."""
        if not self._resizable:                                 # then it has no such edges
            return 0
        area = wintypes.RECT.from_address(m.lParam)
        dpi = _user.GetDpiForWindow(m.hWnd)
        padding = _user.GetSystemMetricsForDpi(92, dpi)
        x, y = (_user.GetSystemMetricsForDpi(i, dpi) + padding for i in (32, 33))
        area.left, area.right, area.bottom = area.left + x, area.right - x, area.bottom - y
        if _user.IsZoomed(m.hWnd):
            info = _Monitor(size=ctypes.sizeof(_Monitor))
            _user.GetMonitorInfoW(_user.MonitorFromWindow(m.hWnd, 2), ctypes.byref(info))
            area.top = max(area.top, info.work.top)             # the rest hangs over the screen's edge
            if area.bottom >= info.all.bottom and area.top <= info.all.top:
                area.bottom -= 1                                # leave a hidden taskbar an edge to come out of
        return 0

    def _what_is_at(self, m) -> int | None:
        at = wintypes.POINT(ctypes.c_short(m.lParam & 0xFFFF).value, ctypes.c_short(m.lParam >> 16 & 0xFFFF).value)
        _user.ScreenToClient(m.hWnd, ctypes.byref(at))
        size = wintypes.RECT()
        _user.GetClientRect(m.hWnd, ctypes.byref(size))
        dpr = self.devicePixelRatioF()
        found = None
        if 0 <= at.x < size.right and 0 <= at.y < self.strip * dpr:
            pos = QtCore.QPoint(int(at.x / dpr), int(at.y / dpr))
            if self.buttons is not None and at.y < EDGE * dpr and not self.isMaximized():
                found = TOPLEFT if at.x < 2 * EDGE * dpr else TOPRIGHT if at.x > size.right - 2 * EDGE * dpr else TOP
            elif self.buttons is not None and self.childAt(pos) is self.buttons.max_btn:
                found = MAXBUTTON                               # Windows shows its snap menu there
            elif self._is_empty(pos):
                found = CAPTION
        if self.buttons is not None and found != MAXBUTTON:
            self.buttons.max_btn.set_lit(False)
        return found

    def _maximise_button(self, m) -> int | None:
        """Windows keeps the mouse to itself over the maximise button, so hover and click come here."""
        button = self.buttons.max_btn
        if m.message == NCLEAVE or m.wParam != MAXBUTTON:
            button.set_lit(False)
            return None
        if m.message == NCMOUSEMOVE:
            if not button.lit:
                button.set_lit(True)
                track = _Track(ctypes.sizeof(_Track), 0x12, m.hWnd, 0)       # say when it leaves
                _user.TrackMouseEvent(ctypes.byref(track))
            return None
        if m.message == NCLUP:
            self.buttons.toggle_max()
        return 0


_noise: dict[bool, QtGui.QImage] = {}


def _grain(light: bool) -> QtGui.QImage:
    """A faint grain: hides the bands a soft gradient would show, and looks like frosted glass."""
    if light not in _noise:
        level = np.random.default_rng(7).integers(0, 5, (128, 128), np.uint8)
        pixels = np.repeat(level[..., None], 4, axis=2)         # specks of white, premultiplied
        if light:
            pixels[..., :3] = 0                                 # or of black, on a light window
        data = pixels.tobytes()              # kept until the picture has its own copy
        _noise[light] = QtGui.QImage(data, 128, 128, 512,
                              QtGui.QImage.Format.Format_ARGB32_Premultiplied).copy()
    return _noise[light]


def wash(size: QtCore.QSize, dpr: float, glass: bool) -> QtGui.QPixmap:
    """Tint, light and grain. glass: see-through, for a picture underneath."""
    w, h = max(1, round(size.width() * dpr)), max(1, round(size.height() * dpr))
    image = QtGui.QImage(w, h, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    if C["plain"]:
        image.fill(QtGui.QColor(C["canvas_top"]))
        return QtGui.QPixmap.fromImage(image)
    p = QtGui.QPainter(image)
    base = QtGui.QLinearGradient(0, 0, 0, h)
    for at, key in ((0, "canvas_top"), (1, "canvas_low")):
        color = QtGui.QColor(C[key])
        color.setAlphaF(C["tint"] if glass else 1.0)
        base.setColorAt(at, color)
    p.fillRect(image.rect(), base)
    for x, y, r, key in ((0.66, 0.20, 0.62, "glow"), (0.10, 1.0, 0.55, "glow_low")):
        light = QtGui.QRadialGradient(x * w, y * h, r * max(w, h))
        color = QtGui.QColor(C[key])
        strength = color.alphaF()
        for at in (0, 0.25, 0.5, 0.75, 1):                      # eases out, so no edge shows
            color.setAlphaF(strength * (1 - at) ** 2)
            light.setColorAt(at, color)
        p.fillRect(image.rect(), light)
    p.fillRect(image.rect(), QtGui.QBrush(_grain(C["light"])))
    p.end()
    return QtGui.QPixmap.fromImage(image)
