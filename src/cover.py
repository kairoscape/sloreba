"""The cover inside a song's file. Only what is in the file is used, nothing is fetched. How it is shown: art.py."""

from __future__ import annotations

import base64

from PySide6 import QtCore, QtGui

WIDTH = 1280                             # it fills the window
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
    """The cover, no larger than it can be seen. For a background thread."""
    data = picture_bytes(path)
    return None if data is None else decode(data)


def decode(data: bytes) -> QtGui.QImage | None:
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
