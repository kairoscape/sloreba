"""The cover inside a song's file, faded into the player: seen at the right, gone where the title is.

Only what is in the file is used, nothing is fetched. A song without a cover looks as it always did.
"""

from __future__ import annotations

import base64

import numpy as np
from PySide6 import QtCore, QtGui

WIDTH, HEIGHT = 640, 360                 # soft and faint, so this is plenty
LARGEST = 24 << 20                       # bytes of a picture worth opening
MOST_PIXELS = 100 << 20                  # 10,000 x 10,000; more is a mistake or a trap
FRONT = 3                                # "front cover", in every kind of tag


def picture_bytes(path: str) -> bytes | None:
    """The front cover in an MP3, FLAC, OGG, OPUS, M4A, WMA, WAV or AIFF; otherwise the first picture."""
    try:
        from mutagen import File as TagFile
        from mutagen.flac import Picture

        file = TagFile(path)
        if file is None:
            return None
        tags = file.tags if file.tags is not None else {}
        found: list[tuple[int, bytes]] = [(p.type, p.data) for p in getattr(file, "pictures", ())]     # FLAC
        if hasattr(tags, "getall"):                                                                 # ID3
            found += [(p.type, p.data) for p in tags.getall("APIC")]
        elif not found:
            found += [(FRONT, bytes(p)) for p in _some(tags, "covr")]                               # M4A
            for text in _some(tags, "metadata_block_picture"):                                      # OGG, OPUS
                p = Picture(base64.b64decode(text))
                found.append((p.type, p.data))
            for p in _some(tags, "WM/Picture"):                                                     # WMA
                found.append(_windows_media(p.value))
    except Exception:  # noqa: BLE001        whatever is wrong with the tags, the song still plays
        return None
    found = [(kind, data) for kind, data in found if data and len(data) <= LARGEST]
    return min(found, key=lambda x: x[0] != FRONT)[1] if found else None


def _some(tags, key: str) -> list:
    try:
        return list(tags.get(key) or [])
    except (KeyError, ValueError):           # a kind of tag that can't have this name
        return []


def _windows_media(value: bytes) -> tuple[int, bytes]:
    """Kind, length, two names that end in a zero, and the picture."""
    size = int.from_bytes(value[1:5], "little")
    return value[0], value[len(value) - size:] if 0 < size <= len(value) else b""


def read(path: str) -> QtGui.QImage | None:
    """The cover, small. For a background thread."""
    data = picture_bytes(path)
    if data is None:
        return None
    buffer = QtCore.QBuffer()
    buffer.setData(data)
    buffer.open(QtCore.QIODevice.OpenModeFlag.ReadOnly)
    reader = QtGui.QImageReader(buffer)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > MOST_PIXELS or min(size.width(), size.height()) < 32:
        return None
    if min(size.width(), size.height()) > WIDTH:
        reader.setScaledSize(size.scaled(WIDTH, WIDTH, QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding))
    image = reader.read()
    return None if image.isNull() else image.convertToFormat(QtGui.QImage.Format.Format_RGB32)


def _ease(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


GREY, STRENGTH, FROM, FULL = 0.55, 0.9, 0.22, 0.85     # how grey, how strong, and where it starts and is all there
BRIGHT, LOW = 0.44, 0.42                               # the brightest it gets, and how much is left at the bottom


def faded(image: QtGui.QImage, shape: float, light: bool) -> QtGui.QImage:
    """The cover for a card this many times as wide as high. Never so bright (in light mode: so dark) that
    text on top is hard to read; the small grey text is at the bottom, so there it is fainter."""
    w, h = (WIDTH, max(1, round(WIDTH / shape))) if shape > WIDTH / HEIGHT else (max(1, round(HEIGHT * shape)), HEIGHT)
    left = round(w * FROM)
    big = image.scaled(w - left, h, QtCore.Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                       QtCore.Qt.TransformationMode.SmoothTransformation)
    big = big.copy((big.width() - (w - left)) // 2, (big.height() - h) // 3, w - left, h)
    big = big.convertToFormat(QtGui.QImage.Format.Format_RGBX8888)
    a = np.frombuffer(big.constBits(), np.uint8).reshape(h, w - left, 4)[..., :3].astype(np.float32) / 255
    grey = (a @ np.float32([0.2126, 0.7152, 0.0722]))[..., None]
    a = grey + (a - grey) * (1 - GREY)
    a = 1 - (1 - a) * BRIGHT if light else a * BRIGHT
    across = _ease(np.linspace(0, 1, w - left, dtype=np.float32) / (FULL - FROM) * (1 - FROM))
    down = 1 - (1 - LOW) * _ease(np.linspace(-0.6, 1, h, dtype=np.float32))
    alpha = STRENGTH * across[None, :] * down[:, None]
    out = np.zeros((h, w, 4), np.uint8)
    out[:, left:, :3] = np.rint(np.clip(a, 0, 1) * alpha[..., None] * 255)
    out[:, left:, 3] = np.rint(alpha * 255)
    pixels = out.tobytes()                   # kept until the picture has its own copy
    return QtGui.QImage(pixels, w, h, w * 4, QtGui.QImage.Format.Format_RGBA8888_Premultiplied).copy()
