"""Moving backgrounds: rain on a window, snow, fireflies, a night sky. A theme asks for one with "scene".

Made to cost next to nothing. The picture is painted once; after that only the few small things that move are
painted again, and only in the open, not behind the cards: those are frosted glass. That also keeps everything
that moves away from text. Nothing moves while the window is hidden, or when the computer is saving energy or
has animations turned off.
"""

from __future__ import annotations

import math
import random
import sys

import numpy as np
from PySide6 import QtCore, QtGui

from . import linux

SCENES = ("rain", "snow", "fireflies", "stars")
FRAME = {"rain": 42, "snow": 50, "fireflies": 66, "stars": 84}       # milliseconds: what moves slowly needs fewer
Rect, Point = QtCore.QRectF, QtCore.QPointF


def calm() -> bool:
    """Has the computer animations turned off, or is it saving energy?"""
    if sys.platform != "win32":
        return linux.calm()
    import ctypes

    moving = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(moving), 0)
    power = (ctypes.c_ubyte * 12)()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power))
    return not moving.value or power[3] == 1


def _color(value: str, alpha: float = 1.0) -> QtGui.QColor:
    c = QtGui.QColor(value)
    c.setAlphaF(min(max(alpha, 0), 1))
    return c


def _glow(p: QtGui.QPainter, x: float, y: float, r: float, color: QtGui.QColor, flat: float = 0.0) -> None:
    """A soft round light. flat: how much of it is evenly bright, as a light out of focus is."""
    g = QtGui.QRadialGradient(x, y, r)
    none = QtGui.QColor(color)
    none.setAlpha(0)
    g.setColorAt(0, color)
    if flat:
        g.setColorAt(flat, color)
    else:
        half = QtGui.QColor(color)
        half.setAlphaF(color.alphaF() * 0.35)
        g.setColorAt(0.4, half)
    g.setColorAt(1, none)
    p.setBrush(g)
    p.drawEllipse(Point(x, y), r, r)


# --- the picture that stands still ---------------------------------------------------------
SOFT = 4                                     # the soft lights are painted this many times smaller: nobody can tell
_made: tuple | None = None                   # the last picture, for all windows


def backdrop(scene: str, size: QtCore.QSize, dpr: float, c: dict) -> QtGui.QImage:
    """Painted once for a screen, in the colours c of the theme. Never too bright (or dark) for text."""
    global _made
    key = (scene, size, dpr, c["key"])
    if _made is None or _made[0] != key:
        _made = (key, still(scene, size, dpr, c))
    return _made[1]


def still(scene: str, size: QtCore.QSize, dpr: float, c: dict) -> QtGui.QImage:
    w, h = max(1, size.width()), max(1, size.height())
    rnd = random.Random(scene)                   # the same picture every time
    soft, sharp = {"rain": (_city, _wet), "snow": (_winter, _hills), "fireflies": (_glade, _grass),
                   "stars": (_haze, _many_stars)}[scene]
    small = QtGui.QImage(math.ceil(w / SOFT), math.ceil(h / SOFT), QtGui.QImage.Format.Format_RGB32)
    p = _painter(small, 1 / SOFT)
    base = QtGui.QLinearGradient(0, 0, 0, h)
    base.setColorAt(0, QtGui.QColor(c["canvas_top"]))
    base.setColorAt(1, QtGui.QColor(c["canvas_low"]))
    p.fillRect(Rect(0, 0, w + SOFT, h + SOFT), base)
    soft(p, w, h, c, rnd)
    p.end()
    image = QtGui.QImage(round(w * dpr), round(h * dpr), QtGui.QImage.Format.Format_RGB32)
    p = _painter(image, dpr)
    p.drawImage(Rect(0, 0, small.width() * SOFT, small.height() * SOFT), _within(small, c))
    sharp(p, w, h, c, rnd)
    p.end()
    return image


def preview(scene: str, size: QtCore.QSize, c: dict) -> QtGui.QImage:
    """The picture with things in it that would move, for the themes in Settings."""
    image = still(scene, size, 1.0, c)
    p = QtGui.QPainter(image)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    rnd = random.Random(3)
    w, h = size.width(), size.height()
    for kind, count in _CAST[scene]:
        for _ in range(max(4, count // 3) if kind is not _Shooting else 0):
            name, _strong, (x, y, wide, high) = kind(rnd, w, h).look()
            p.drawImage(Rect(x, y, wide * 1.8, high * 1.8), _drawing(name, c))      # it is shown much smaller
    p.end()
    return image


def _painter(image: QtGui.QImage, scale: float) -> QtGui.QPainter:
    p = QtGui.QPainter(image)
    p.setRenderHints(QtGui.QPainter.RenderHint.Antialiasing | QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    p.scale(scale, scale)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    return p


def _within(image: QtGui.QImage, c: dict) -> QtGui.QImage:
    """No part brighter than c["most"] in the dark, or darker in the light: text was made to be read up to there."""
    a = np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.width(), 4)[..., :3]
    x = a.astype(np.float32) / 255
    bright = (x ** 2.2) @ np.float32([0.0722, 0.7152, 0.2126])      # blue comes first
    most = c["most"]
    if c["light"]:                               # towards white, just enough
        x += (1 - x) * np.clip((most - bright) / np.maximum(1 - bright, 1e-4), 0, 1)[..., None] ** 0.8
    else:
        most *= 0.8                              # some room for what is drawn on top: hills, drops, stars
        x *= np.minimum(1, (most / np.maximum(bright, 1e-6)) ** (1 / 2.2))[..., None]
    out = np.full(a.shape[:2] + (4,), 255, np.uint8)
    out[..., :3] = np.rint(np.clip(x, 0, 1) * 255)
    pixels = out.tobytes()                       # kept until the picture has its own copy
    return QtGui.QImage(pixels, image.width(), image.height(), image.width() * 4,
                        QtGui.QImage.Format.Format_RGB32).copy()


def _city(p, w, h, c, rnd) -> None:
    """The lights of a city at night, out of focus behind the glass."""
    lamps = [c["accent"], c["accent_far"], "#FFB45E", "#FF8A5C", "#FFD9A0"]
    for x, y, r in ((0.2, 0.75, 0.3), (0.62, 0.6, 0.34), (0.95, 0.8, 0.28)):
        _glow(p, x * w, y * h, r * w, _color("#FFA35C" if r < 0.33 else c["accent"], 0.13))
    for _ in range(round(w * h / 13000)):
        y = h * min(max(rnd.gauss(0.62, 0.2), 0), 1)
        r = rnd.uniform(9, 30) * (1.6 if rnd.random() < 0.2 else 1)
        _glow(p, rnd.uniform(0, w), y, r, _color(rnd.choice(lamps), rnd.uniform(0.06, 0.34)), 0.5)


def _wet(p, w, h, c, rnd) -> None:
    """Small drops that stay where they are."""
    drops = {r: _drawing("bead", c, r) for r in (0.8, 1.1, 1.6, 2.3, 3.2)}
    sizes = (0.8,) * 8 + (1.1,) * 8 + (1.6,) * 5 + (2.3,) * 3 + (3.2,)
    for _ in range(round(w * h / 750)):
        r = rnd.choice(sizes)
        p.setOpacity(rnd.uniform(0.35, 0.95))
        x, y, tall = rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(1, 1.35)
        p.drawImage(Rect(x - r, y - r, 2 * r, 2 * r * tall), drops[r])
    p.setOpacity(1)


def _bead(p, x: float, y: float, r: float, light: bool, strength: float = 1.0) -> None:
    """A drop on glass shows the world upside down: dark above, bright below."""
    g = QtGui.QLinearGradient(x, y - r, x, y + r)
    if light:
        g.setColorAt(0, QtGui.QColor(70, 90, 115, round(80 * strength)))
        g.setColorAt(1, QtGui.QColor(255, 255, 255, round(230 * strength)))
    else:
        g.setColorAt(0, QtGui.QColor(0, 0, 0, round(110 * strength)))
        g.setColorAt(0.5, QtGui.QColor(150, 175, 205, round(50 * strength)))
        g.setColorAt(1, QtGui.QColor(215, 232, 255, round(150 * strength)))
    p.setBrush(g)
    p.drawEllipse(Point(x, y), r * 0.92, r * 1.08)


def _winter(p, w, h, c, rnd) -> None:
    for _ in range(9):
        _glow(p, rnd.uniform(0, w), rnd.uniform(0, h), rnd.uniform(0.2, 0.42) * w,
              _color(rnd.choice([c["accent"], c["accent_far"]]), 0.12))


def _hills(p, w, h, c, rnd) -> None:
    for depth, alpha in ((0.82, 0.03), (0.88, 0.045), (0.94, 0.05)):    # of snow
        hill = QtGui.QPainterPath(Point(0, h))
        a, b = rnd.uniform(0, 6), rnd.uniform(0.6, 1.3)
        for i in range(41):
            x = w * i / 40
            hill.lineTo(x, h * (depth + 0.035 * math.sin(a + b * 6 * i / 40) + 0.012 * math.sin(a * 2 + i / 3)))
        hill.lineTo(w, h)
        p.setBrush(_color("#9DB4CF" if c["light"] else "#DCE9FF", alpha))
        p.drawPath(hill)


def _glade(p, w, h, c, rnd) -> None:
    for _ in range(7):
        _glow(p, rnd.uniform(0, w), rnd.uniform(0.3, 1) * h, rnd.uniform(0.16, 0.36) * w, _color(c["accent"], 0.09))


def _grass(p, w, h, c, rnd) -> None:
    ink = "#35513F" if c["light"] else "#000000"
    for _ in range(round(w / 5)):
        x, high, lean = rnd.uniform(-10, w), rnd.uniform(0.05, 0.24) * h, rnd.uniform(-26, 26)
        blade = QtGui.QPainterPath(Point(x, h))
        blade.quadTo(x + lean * 0.3, h - high * 0.6, x + lean, h - high)
        blade.quadTo(x + lean * 0.3 + 3, h - high * 0.6, x + 4, h)
        p.setBrush(_color(ink, rnd.uniform(0.10, 0.4) * (0.5 if c["light"] else 1)))
        p.drawPath(blade)


def _haze(p, w, h, c, rnd) -> None:
    for i in range(26):                          # the milky way, across a corner
        t = i / 25
        _glow(p, w * (0.05 + 0.95 * t), h * (0.95 - 0.85 * t) + rnd.gauss(0, 0.05) * h, rnd.uniform(0.1, 0.22) * w,
              _color(rnd.choice([c["accent"], c["accent_far"]]), 0.05))


def _many_stars(p, w, h, c, rnd) -> None:
    ink = "#51618A" if c["light"] else "#FFFFFF"
    for _ in range(round(w * h / 1500)):
        r = rnd.choice((0.4, 0.5, 0.6, 0.8, 1.1))
        p.setBrush(_color(ink, rnd.uniform(0.12, 0.6)))
        p.drawEllipse(Point(rnd.uniform(0, w), rnd.uniform(0, h)), r, r)


# --- what moves ----------------------------------------------------------------------------
class _Thing:
    """One thing that moves. area(): where it is painted."""

    def __init__(self, rnd: random.Random, w: float, h: float) -> None:
        self.rnd, self.x, self.y = rnd, rnd.uniform(0, w), rnd.uniform(0, h)

    def move(self, dt: float, w: float, h: float) -> None:
        raise NotImplementedError

    def look(self) -> tuple[str, float, tuple]:
        """Which drawing, how strong, and where."""
        raise NotImplementedError


class _Drop(_Thing):
    """Runs down the glass, stops, and runs on, with a wet trail behind it."""

    SIZES = (3.0, 3.6, 4.4, 5.6)

    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.r, self.v, self.goal, self.wait = rnd.choice(self.SIZES), 0.0, 0.0, rnd.uniform(0, 4)

    def move(self, dt, w, h) -> None:
        self.wait -= dt
        if self.wait <= 0:
            runs = self.goal == 0
            self.goal = self.rnd.uniform(50, 230) if runs else 0.0
            self.wait = self.rnd.uniform(0.5, 1.8) if runs else self.rnd.uniform(0.6, 4)
        self.v += (self.goal - self.v) * min(1, dt * 5)
        if self.goal == 0 and self.v < 4:
            self.v = 0.0
        self.y += self.v * dt
        if self.y - 70 > h:
            self.x, self.y, self.r = self.rnd.uniform(0, w), -10.0, self.rnd.choice(self.SIZES)

    def look(self):
        tail = self.r * 3 + min(60, self.v * 0.35) // 3 * 3                 # few lengths: each is drawn once
        return "drop", 1.0, (self.x - self.r, self.y - tail, self.r * 2, tail + self.r)


class _Streak(_Thing):
    """Rain that falls behind the glass."""

    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.far = rnd.choice((0.45, 0.6, 0.8, 1.0))

    def move(self, dt, w, h) -> None:
        self.y += 820 * self.far * dt
        if self.y > h + 40:
            self.x, self.y = self.rnd.uniform(0, w), self.rnd.uniform(-200, -40)

    def look(self):
        return "streak", 0.55 * self.far, (self.x, self.y, 1.6, 46 * self.far)


class _Flake(_Thing):
    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.r = rnd.choice((1.3, 1.6, 2.0, 2.6, 3.6, 5.0))
        self.turn, self.x0 = rnd.uniform(0, 6), self.x

    def move(self, dt, w, h) -> None:
        self.y += (14 + self.r * 9) * dt
        self.turn += dt * 0.8
        if self.y - 8 > h:
            self.x0, self.y = self.rnd.uniform(0, w), -8.0
        self.x = self.x0 + math.sin(self.turn) * (6 + self.r * 3)

    def look(self):
        return "flake", 0.9 if self.r < 3 else 0.5, (self.x - self.r, self.y - self.r, self.r * 2, self.r * 2)


class _Firefly(_Thing):
    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.way, self.pulse, self.speed = rnd.uniform(0, 6.3), rnd.uniform(0, 6.3), rnd.uniform(0.5, 1.3)
        self.y = h * rnd.uniform(0.1, 1)

    def move(self, dt, w, h) -> None:
        self.way += self.rnd.gauss(0, 1.6) * math.sqrt(dt)
        self.pulse += dt * self.speed
        self.x += math.cos(self.way) * 20 * dt
        self.y += math.sin(self.way) * 14 * dt
        if not (-20 < self.x < w + 20 and 0 < self.y < h + 20):
            self.way = math.atan2(h * 0.6 - self.y, w / 2 - self.x)      # turns back

    def look(self):
        r = 13.0
        return "firefly", max(0.0, math.sin(self.pulse)) ** 1.5, (self.x - r, self.y - r, 2 * r, 2 * r)


class _Star(_Thing):
    """Twinkles where it is."""

    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.r, self.pulse, self.speed = rnd.uniform(2.6, 5), rnd.uniform(0, 6.3), rnd.uniform(0.6, 1.9)

    def move(self, dt, w, h) -> None:
        self.pulse += dt * self.speed

    def look(self):
        strong = round((0.25 + 0.75 * (0.5 + 0.5 * math.sin(self.pulse))) * 16) / 16      # else nearly every one
        return "star", strong, (self.x - self.r, self.y - self.r, self.r * 2, self.r * 2)       # each time


class _Shooting(_Thing):
    """Now and then one falls."""

    def __init__(self, rnd, w, h) -> None:
        super().__init__(rnd, w, h)
        self.wait, self.t = rnd.uniform(3, 12), 1.0

    def move(self, dt, w, h) -> None:
        if self.t < 1:
            self.t += dt * 1.5
            self.x += 620 * dt
            self.y += 250 * dt
            return
        self.wait -= dt
        if self.wait <= 0:
            self.wait, self.t = self.rnd.uniform(9, 26), 0.0
            self.x, self.y = self.rnd.uniform(0, w * 0.7), self.rnd.uniform(0, h * 0.4)

    def look(self):
        return "shooting", math.sin(math.pi * min(self.t, 1)), (self.x, self.y, 110, 46)


# how many of each on a window of 1000 x 800
_CAST = {"rain": ((_Drop, 26), (_Streak, 26)), "snow": ((_Flake, 110),), "fireflies": ((_Firefly, 30),),
         "stars": ((_Star, 46), (_Shooting, 1))}
_DRAWN = 4                                   # times the size the drawings are made at


def _drawing(name: str, c: dict, r: float = 0) -> QtGui.QImage:
    """Each kind of thing is drawn once, large; after that it is only copied."""
    w, h = {"drop": (10, 40), "streak": (2, 40), "shooting": (110, 46)}.get(name, (20, 20))
    image = QtGui.QImage(w * _DRAWN, h * _DRAWN, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QtGui.QPainter(image)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.scale(_DRAWN, _DRAWN)
    p.setPen(QtCore.Qt.PenStyle.NoPen)
    light = c["light"]
    if name == "bead":
        p.scale(10 / r, 10 / r)
        _bead(p, r, r, r, light)
    elif name == "drop":
        trail = QtGui.QLinearGradient(0, 0, 0, 34)
        ink = QtGui.QColor(80, 105, 135) if light else QtGui.QColor(205, 225, 250)
        for at, alpha in ((0, 0), (1, 70 if light else 60)):
            ink.setAlpha(alpha)
            trail.setColorAt(at, ink)
        p.setBrush(trail)
        p.drawRoundedRect(Rect(3.2, 0, 3.6, 36), 1.8, 1.8)
        p.save()
        p.translate(5, 35)
        p.scale(1, 1)
        _bead(p, 0, 0, 4.5, light, 1.25)
        p.setBrush(QtGui.QColor(255, 255, 255, 210))
        p.drawEllipse(Point(-1.3, -1.9), 0.9, 0.9)
        p.restore()
    elif name == "streak":
        g = QtGui.QLinearGradient(0, 0, 0, 40)
        ink = QtGui.QColor(70, 95, 130) if light else QtGui.QColor(190, 215, 250)
        for at, alpha in ((0, 0), (0.8, 120), (1, 0)):
            ink.setAlpha(alpha)
            g.setColorAt(at, ink)
        p.fillRect(Rect(0, 0, 2, 40), g)
    elif name == "flake":
        _glow(p, 10, 10, 10, QtGui.QColor(96, 130, 178, 235) if light else QtGui.QColor(240, 246, 255, 220), 0.45)
    elif name == "firefly":
        _glow(p, 10, 10, 10, _color(c["accent"], 0.75))
        p.setBrush(_color(c["accent"] if light else "#FFFBE0", 1))
        p.drawEllipse(Point(10, 10), 1.25, 1.25)
    elif name == "star":
        ink = c["accent"] if light else "#FFFFFF"
        _glow(p, 10, 10, 9, _color(ink, 0.55))
        p.setBrush(_color(ink, 1))
        p.drawEllipse(Point(10, 10), 2.6, 2.6)
    else:
        g = QtGui.QLinearGradient(0, 0, 108, 44)
        g.setColorAt(0, _color("#FFFFFF", 0))
        g.setColorAt(1, _color(c["accent"] if light else "#FFFFFF", 0.9))
        p.setPen(QtGui.QPen(QtGui.QBrush(g), 1.6, QtCore.Qt.PenStyle.SolidLine, QtCore.Qt.PenCapStyle.RoundCap))
        p.drawLine(Point(1, 1), Point(108, 44))
    p.end()
    return image


class Scene:
    """The moving part, for one window."""

    def __init__(self, name: str, c: dict) -> None:
        self.name, self.key, self._c = name, c["key"], c
        self._things: list[_Thing] = []
        self._looks: list[tuple[str, float, tuple]] = []     # of each: drawing, strength, (x, y, w, h)
        self._size = (0, 0)
        self._drawings: dict[tuple, QtGui.QPixmap] = {}
        self._rnd = random.Random()

    def move(self, dt: float, w: int, h: int, cards: list[QtCore.QRect]) -> QtGui.QRegion:
        """Go on by so many seconds. Returns where the window has to be painted again: not behind the cards."""
        if (w, h) != self._size:
            self._cast(w, h)
        sides = [(r.x(), r.y(), r.x() + r.width(), r.y() + r.height()) for r in cards]
        region = QtGui.QRegion()
        for i, thing in enumerate(self._things):
            before = self._looks[i]
            thing.move(dt, w, h)
            after = self._looks[i] = thing.look()
            if before == after:
                continue
            for _, strong, (x, y, wide, high) in (before, after):
                if strong > 0.02:
                    x0, y0, x1, y1 = int(x) - 1, int(y) - 1, int(x + wide) + 2, int(y + high) + 2
                    for a, b, c, d in sides:
                        if x0 >= a and y0 >= b and x1 <= c and y1 <= d:
                            break
                    else:
                        region += QtCore.QRect(x0, y0, x1 - x0, y1 - y0)
        for r in cards:
            region -= r
        return region

    def _cast(self, w: int, h: int) -> None:
        """As many as the window has room for. Those that are there stay."""
        self._size = (w, h)
        room = min(3.0, w * h / 800_000)
        things = []
        for kind, count in _CAST[self.name]:
            have = [t for t in self._things if type(t) is kind and t.x < w and t.y < h + 80]
            count = max(1, round(count * room))
            things += (have + [kind(self._rnd, w, h) for _ in range(count - len(have))])[:count]
        self._things, self._looks = things, [t.look() for t in things]

    def paint(self, p: QtGui.QPainter, region: QtGui.QRegion, dpr: float) -> None:
        for name, strong, (x, y, w, h) in self._looks:
            if strong > 0.02 and region.intersects(QtCore.QRect(int(x) - 1, int(y) - 1, int(w) + 3, int(h) + 3)):
                size = (name, max(1, round(w * dpr)), max(1, round(h * dpr)))
                picture = self._drawings.get(size)
                if picture is None:                  # in each size once: scaling costs more than copying
                    picture = self._drawings[size] = QtGui.QPixmap.fromImage(_drawing(name, self._c).scaled(
                        size[1], size[2], QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation))
                    picture.setDevicePixelRatio(dpr)
                p.setOpacity(strong)
                p.drawPixmap(Point(x, y), picture)
        p.setOpacity(1)
