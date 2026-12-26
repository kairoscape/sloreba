"""The desktop picture, heavily blurred: what the app's glass lets through.

Windows has glass of its own, but turns it into a flat colour for windows in the background, to save
power, and on some computers altogether. This looks the same everywhere, and costs nothing while the
window stands still. The picture never leaves the computer.

On Linux it works on GNOME, Ubuntu's desktop. Wayland doesn't tell a window where it is, so there it shows what lies
behind the middle of the screen.
"""

from __future__ import annotations

import os
import sys

import numpy as np
from PySide6 import QtCore, QtGui

from . import linux
from .themes import through

WIDTH, HEIGHT = 240, 135                 # plenty: nothing sharp is left
BLUR = 9


def _wallpaper() -> str:
    """The picture's file, or "" for a plain desktop, or when transparency is off in Windows' settings."""
    if sys.platform != "win32":
        return linux.wallpaper() if QtGui.QGuiApplication.platformName() in ("wayland", "xcb") else ""
    if QtGui.QGuiApplication.platformName() != "windows":
        return ""
    import ctypes
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            if not winreg.QueryValueEx(key, "EnableTransparency")[0]:
                return ""
    except OSError:
        pass
    path = ctypes.create_unicode_buffer(1024)
    ctypes.windll.user32.SystemParametersInfoW(0x73, 1024, path, 0)
    return path.value if os.path.isfile(path.value) else ""


def blurred(image: QtGui.QImage) -> np.ndarray:
    """HEIGHT x WIDTH x 3, 0 to 1. The middle of the picture, in the shape of a normal screen."""
    small = image.scaled(WIDTH, HEIGHT, QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                         QtCore.Qt.TransformationMode.SmoothTransformation)
    small = small.copy((small.width() - WIDTH) // 2, (small.height() - HEIGHT) // 2, WIDTH, HEIGHT)
    small = small.convertToFormat(QtGui.QImage.Format.Format_RGBX8888)
    a = np.frombuffer(small.constBits(), np.uint8).reshape(HEIGHT, WIDTH, 4)[..., :3] / 255.0
    reach = np.arange(-3 * BLUR, 3 * BLUR + 1)
    weights = np.exp(-0.5 * (reach / BLUR) ** 2)
    weights /= weights.sum()
    for axis in (0, 1):
        pad = [(3 * BLUR, 3 * BLUR) if i == axis else (0, 0) for i in range(3)]
        a = np.apply_along_axis(np.convolve, axis, np.pad(a, pad, mode="edge"), weights, "valid")
    return a


def behind_glass(a: np.ndarray, light: bool) -> QtGui.QImage:
    """Rich colours, but never so bright (or, in light mode, so dark) that text on top gets hard to read."""
    grey = a.mean(axis=2, keepdims=True)
    a = np.clip(grey + (a - grey) * 1.5, 0, 1)
    a = through(a, light)
    # Its edges go on for half a screen all round, for a window that hangs over the side.
    a = np.pad(a, ((HEIGHT // 2,) * 2, (WIDTH // 2,) * 2, (0, 0)), mode="edge")
    pixels = np.dstack([(a * 255).round().astype(np.uint8), np.full(a.shape[:2], 255, np.uint8)])
    data = pixels.tobytes()                  # kept until the picture has its own copy
    return QtGui.QImage(data, a.shape[1], a.shape[0], a.shape[1] * 4,
                        QtGui.QImage.Format.Format_RGBX8888).convertToFormat(QtGui.QImage.Format.Format_RGB32)


class _Read(QtCore.QRunnable):
    def __init__(self, path: str, done) -> None:
        super().__init__()
        self._path, self._done = path, done

    def run(self) -> None:
        reader = QtGui.QImageReader(self._path)
        size = reader.size()
        if size.isValid():                                   # a photo can be read small right away
            reader.setScaledSize(size.scaled(WIDTH * 2, HEIGHT * 2,
                                             QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding))
        image = reader.read()
        self._done.emit(None if image.isNull() else blurred(image))


class _Find(QtCore.QRunnable):
    def __init__(self, done) -> None:
        super().__init__()
        self._done = done

    def run(self) -> None:
        self._done.emit(_wallpaper())


class Desktop(QtCore.QObject):
    """Shared by the app's windows. changed: there is a new picture."""

    changed = QtCore.Signal()
    _ready = QtCore.Signal(object)
    _found = QtCore.Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._seen: tuple | None = None
        self._picture: np.ndarray | None = None
        self._made: dict[bool, QtGui.QImage] = {}
        self._ready.connect(self._take)
        self._found.connect(self._look_at)

    def look(self) -> None:
        """Read the picture if it is another one than last time. Off the main thread: it may be large, and
        on Linux already asking which one it is takes a moment."""
        if linux.LINUX:
            QtCore.QThreadPool.globalInstance().start(_Find(self._found))
        else:
            self._look_at(_wallpaper())

    def _look_at(self, path: str) -> None:
        seen = (path, os.path.getmtime(path) if path else 0)
        if seen == self._seen:
            return
        self._seen = seen
        if path:
            QtCore.QThreadPool.globalInstance().start(_Read(path, self._ready))
        elif self._picture is not None:
            self._take(None)

    def _take(self, picture: np.ndarray | None) -> None:
        self._picture, self._made = picture, {}
        self.changed.emit()

    def image(self, light: bool) -> QtGui.QImage | None:
        if self._picture is None:
            return None
        if light not in self._made:
            self._made[light] = behind_glass(self._picture, light)
        return self._made[light]

    @staticmethod
    def part(window: QtCore.QRectF, screen: QtCore.QRect) -> QtCore.QRectF:
        """The part of image() that lies behind an area of the screen."""
        across, down = WIDTH / screen.width(), HEIGHT / screen.height()
        return QtCore.QRectF((window.x() - screen.x()) * across + WIDTH // 2,
                             (window.y() - screen.y()) * down + HEIGHT // 2,
                             window.width() * across, window.height() * down)


desktop = Desktop()
