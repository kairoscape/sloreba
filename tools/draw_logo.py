"""Draw the logo, a snail whose shell is the groove of a record, everywhere it is used:
assets/sloreba.svg, the Android launcher and notification icons, and the line the Android app draws it with.

Run it after changing a shape here, then tools/make_icon.py for the Windows icon.
"""
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "android/app/src/main/res/drawable"
UI = ROOT / "android/app/src/main/java/com/kairoscape/sloreba/ui"

FLOOR = 134.0                      # from the middle of the shell down to the foot


def shell(turns: float, inner: float) -> list[tuple[float, float]]:
    """From the middle outwards, ending at the foot, level."""
    n = round(turns * 24)
    points = []
    for i in range(n + 1):
        t = i / n
        grown = t if t < .9 else .9 + .1 * math.sin((t - .9) / .1 * math.pi / 2) * (2 / math.pi) + (t - .9) * (1 - 2 / math.pi)
        r = inner + (FLOOR - inner) * grown
        angle = math.radians(90 - turns * 360 * (1 - t))
        points.append((r * math.cos(angle), r * math.sin(angle)))
    return points


def curve(points) -> str:
    """A smooth line through all of them."""
    d = f"M{points[0][0]:.1f},{points[0][1]:.1f}"
    for i in range(len(points) - 1):
        a, b, c, e = points[max(i - 1, 0)], points[i], points[i + 1], points[min(i + 2, len(points) - 1)]
        d += "C{:.1f},{:.1f} {:.1f},{:.1f} {:.1f},{:.1f}".format(
            b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6, c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, *c)
    return d


def place(d: str, k: float, dx: float, dy: float) -> str:
    """The same line, k times as large, somewhere else."""
    out, number, x = "", "", True

    def flush():
        nonlocal out, number, x
        if number:
            out += f"{float(number) * k + (dx if x else dy):.2f}"
            number, x = "", not x

    for ch in d:
        if ch.isdigit() or ch in ".-":
            number += ch
        else:
            flush()
            out += ch
    flush()
    return out


def snail(turns=2.5, inner=9.0):
    """Lines and dots, around the middle of the whole snail. Lines: (path, width)."""
    body = curve(shell(turns, inner)) + f"L108,{FLOOR}C172,{FLOOR} 180,84 178,4"
    tail = f"M0,{FLOOR}L-134,{FLOOR}"
    horns = "M178,4C176,-28 166,-46 156,-58M178,4C184,-28 200,-43 217,-50"
    return [(body, 30), (tail, 30), (horns, 16)], [(154, -61, 14), (220, -52, 14)]


MIDDLE = (-41.0, 0.0)              # what brings the snail as a whole to the middle


def write(path: Path, text: str):
    path.write_text(text, encoding="utf-8", newline="\n")
    print(path.relative_to(ROOT))


def svg():
    lines, dots = snail()
    k, dx, dy = .84, 256 + MIDDLE[0] * .84, 256 - 6
    shapes = "".join(f'\n    <path d="{place(d, k, dx, dy)}" stroke-width="{w * k:.1f}"/>' for d, w in lines)
    eyes = "".join(f'\n    <circle cx="{x * k + dx:.1f}" cy="{y * k + dy:.1f}" r="{r * k:.1f}"/>' for x, y, r in dots)
    write(ROOT / "assets/sloreba.svg", f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <!-- drawn by tools/draw_logo.py -->
  <defs>
    <linearGradient id="night" x1="0" y1="0" x2="0.35" y2="1">
      <stop offset="0" stop-color="#24262b"/>
      <stop offset="1" stop-color="#08090b"/>
    </linearGradient>
  </defs>
  <rect x="32" y="32" width="448" height="448" rx="104" fill="url(#night)"/>
  <rect x="34" y="34" width="444" height="444" rx="102" fill="none" stroke="#fff" stroke-opacity=".13" stroke-width="4"/>
  <g fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round">{shapes}
  </g>
  <g fill="#fff">{eyes}
  </g>
</svg>
''')


def vector(name: str, body: str, size: int, extra: str = ""):
    write(RES / name, f'''<vector xmlns:android="http://schemas.android.com/apk/res/android"{extra}
    android:width="{size}dp" android:height="{size}dp" android:viewportWidth="{size}" android:viewportHeight="{size}">
    <!-- drawn by tools/draw_logo.py -->
{body}</vector>
''')


def android(k: float, middle: float, dy: float, parts, thicker=1.0) -> str:
    lines, dots = parts
    dx = middle + MIDDLE[0] * k
    out = "".join(
        f'    <path android:pathData="{place(d, k, dx, middle + dy)}" android:strokeColor="#fff"\n'
        f'        android:strokeWidth="{w * k * thicker:.2f}" android:strokeLineCap="round" android:strokeLineJoin="round" />\n' for d, w in lines)
    for x, y, r in dots:
        r *= k * thicker
        out += f'    <path android:pathData="M{x * k + dx - r:.2f},{y * k + middle + dy:.2f}a{r:.2f},{r:.2f} 0,1 1,{2 * r:.2f} 0a{r:.2f},{r:.2f} 0,1 1,{-2 * r:.2f} 0" android:fillColor="#fff" />\n'
    return out


def launcher():
    vector("ic_launcher_back.xml", '''    <path android:pathData="M0,0h108v108h-108z">
        <aapt:attr name="android:fillColor">
            <gradient android:type="linear" android:startX="18" android:startY="12" android:endX="46" android:endY="96">
                <item android:offset="0" android:color="#24262b" />
                <item android:offset="1" android:color="#08090b" />
            </gradient>
        </aapt:attr>
    </path>
''', 108, ' xmlns:aapt="http://schemas.android.com/aapt"')
    # A round launcher shows a circle of 72, and 66 of it for sure.
    for name in ("ic_launcher_front.xml", "ic_launcher_mono.xml"):
        vector(name, android(.146, 54, -.6, snail()), 108)
    vector("ic_playing.xml", android(.0565, 12, 0, snail(1.75, 14), 1.22), 24)


def kotlin():
    lines, _ = snail()
    write(UI / "SnailLine.kt", f'''package com.kairoscape.sloreba.ui

// Drawn by tools/draw_logo.py. The middle of the shell is at 0, 0.
internal const val SNAIL_FLOOR = {FLOOR:.0f}f
internal const val SNAIL_MIDDLE = {MIDDLE[0]:.0f}f
internal const val SNAIL_BODY = "{lines[0][0]}"
internal const val SNAIL_HORNS = "{lines[2][0]}"
''')


if __name__ == "__main__":
    svg()
    launcher()
    kotlin()
