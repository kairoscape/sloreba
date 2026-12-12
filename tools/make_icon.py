"""Build assets/slowverb.ico (Windows app icon) from assets/slowverb.svg.

    python tools/make_icon.py

Packs PNG images at the sizes Windows asks for (taskbar, Start menu, Explorer) into one .ico.
Run it again after changing the SVG, and commit the .ico.
"""

from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtSvg  # noqa: E402

SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]
ROOT = Path(__file__).resolve().parent.parent


def png_bytes(renderer: QtSvg.QSvgRenderer, size: int) -> bytes:
    img = QtGui.QImage(size, size, QtGui.QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    renderer.render(p, QtCore.QRectF(0, 0, size, size))
    p.end()
    buf = QtCore.QBuffer()
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def main() -> int:
    app = QtGui.QGuiApplication(sys.argv)  # noqa: F841 — Qt needs one to render
    renderer = QtSvg.QSvgRenderer(str(ROOT / "assets" / "slowverb.svg"))
    images = [png_bytes(renderer, s) for s in SIZES]

    # ICO: 6-byte header, a 16-byte entry per image, then the PNG data.
    out = bytearray(struct.pack("<HHH", 0, 1, len(SIZES)))
    offset = 6 + 16 * len(SIZES)
    for size, data in zip(SIZES, images):
        side = 0 if size >= 256 else size            # 0 means 256 in an ICO entry
        out += struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    for data in images:
        out += data
    target = ROOT / "assets" / "slowverb.ico"
    target.write_bytes(out)
    print(f"Wrote {target} ({len(out) // 1024} KB, sizes {SIZES})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
