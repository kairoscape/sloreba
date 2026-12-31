"""Themes: the app's colours. Each one is a small text file, so anyone can make one and share it.

The ones that come with the app are in assets/themes; your own are in the folder own_folder().

    {
      "name": "Ocean",
      "accent": "#2DD4BF",
      "accent2": "#38BDF8",
      "background": "#0B1220"
    }

Only "accent" is needed. Every theme works dark and light: the rest is worked out from these. "scene" adds a
moving background: "rain", "snow", "fireflies" or "stars". To set
more by hand, for one of the two, add "dark": {...} or "light": {...} with any of KEYS in it.
Text that would be hard to read on a theme is made lighter or darker until it isn't.
"""

from __future__ import annotations

import colorsys
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PySide6 import QtCore

from . import settings
from .app import NAME, ROOT
from .scenes import SCENES

KEYS = ("accent", "accent2", "background", "background2", "side", "card", "card2", "panel", "glow", "glow2",
        "text", "muted", "accent_text", "play", "error")
DEFAULT = "mono"
OWN = "own/"                             # what the ids of people's own themes start with
LARGEST = 64 * 1024                      # bytes; a theme is a handful of lines


class ThemeError(ValueError):
    """What is wrong with a theme file, in words for its maker."""


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    colors: dict = field(hash=False)     # KEYS, and "dark" / "light" with KEYS of their own
    path: Path | None = None             # of someone's own theme

    def palette(self, light: bool) -> dict:
        """Every colour the app draws with."""
        return _palette(self.id, light, self.colors | self.colors.get("light" if light else "dark", {}),
                        "background" in self.colors.get("light", {}))


# --- colours -------------------------------------------------------------------------------
def _rgb(color: str) -> tuple[float, float, float]:
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def _hex(rgb) -> str:
    return "#" + "".join(f"{round(min(max(v, 0), 1) * 255):02X}" for v in rgb)


def _tone(color: str, light: float, most: float = 1.0) -> str:
    """The same hue, this light, and at most so strong."""
    h, _, s = colorsys.rgb_to_hls(*_rgb(color))
    return _hex(colorsys.hls_to_rgb(h, min(max(light, 0), 1), min(s, most)))


def _lift(color: str, by: float) -> str:
    return _tone(color, colorsys.rgb_to_hls(*_rgb(color))[1] + by)


def _a(color: str, percent: float) -> str:
    """"#RRGGBB" at so many percent, the way Qt writes it: "#AARRGGBB"."""
    return f"#{round(percent * 2.55):02x}{color[1:]}"


def over(top: str, percent: float, below) -> tuple[float, float, float]:
    """The colour seen when `top` lies over `below` like tinted glass."""
    return tuple(b + (t - b) * percent / 100 for t, b in zip(_rgb(top), below))


def _bright(rgb) -> float:
    r, g, b = (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    """How well one colour reads on another: 1 not at all, 4.5 well, 21 black on white."""
    one, two = sorted((_bright(a), _bright(b)), reverse=True)
    return (one + 0.05) / (two + 0.05)


def through(v, light: bool):
    """How bright the desktop shows behind the glass, 0 to 1. The strongest parts give way the most, so
    text on top stays easy to read."""
    return 1 - 0.42 * (1 - v) / (1 + 0.35 * (1 - v)) if light else 0.62 * v / (1 + 0.38 * v)


# How much each sheet of glass covers, in percent: dark, light.
TINT, SIDE, CARD, CARD2, PANEL = (57, 58), (55, 51), (67, 83), (71, 73), (56, 61)


def _readable(color: str, on: list, least: float, light: bool) -> str:
    """The colour, moved towards white (or black, in light mode) until it reads well on all of these."""
    at = colorsys.rgb_to_hls(*_rgb(color))[1]
    hue = color                                              # near white and black it would get lost
    while min(contrast(_rgb(color), x) for x in on) < least and at != (0 if light else 1):
        at = min(max(at + (-0.02 if light else 0.02), 0), 1)
        color = _tone(hue, at)
    return color


def _palette(name: str, light: bool, c: dict, light_background: bool) -> dict:
    accent = c["accent"]
    accent2 = c.get("accent2", accent)
    base = c.get("background", _tone(accent, 0.055, 0.3))
    at = colorsys.rgb_to_hls(*_rgb(base))[1]
    if light:
        base = _tone(base, max(at, 0.9), 0.6) if light_background else _tone(base, 0.96, 0.35)
        rest = {"background2": _lift(base, -0.045), "side": "#FFFFFF", "card": "#FFFFFF", "card2": "#FFFFFF",
                "panel": "#FFFFFF", "text": _tone(base, 0.11, 0.35), "muted": _tone(base, 0.36, 0.18),
                "error": "#B42318", "play": _tone(base, 0.11, 0.35)}
        solid, menu = base, "#FFFFFF"
    else:
        base = _tone(base, min(at, 0.1), 0.6)
        rest = {"background2": _lift(base, 0.03), "side": _lift(base, 0.04), "card": _lift(base, 0.11),
                "card2": _lift(base, 0.07), "panel": _lift(base, 0.05), "text": _tone(base, 0.97, 0.35),
                "muted": _tone(base, 0.71, 0.18), "error": "#FF9C9C", "play": _tone(base, 0.97, 0.35)}
        solid, menu = _lift(base, 0.035), _lift(base, 0.09 if base != "#000000" else 0.05)     # black stays black
    c = rest | {"glow": accent, "glow2": accent2} | c | {"background": base, "accent2": accent2}
    for key in ("background2", "side", "card", "card2", "panel"):      # dark stays dark, light stays light
        at = colorsys.rgb_to_hls(*_rgb(c[key]))[1]
        if (at < 0.85) if light else (at > 0.2):
            c[key] = _tone(c[key], 0.85 if light else 0.2, 0.6)
    i = int(light)

    # Everything text can lie on, over the darkest and the brightest desktop there is.
    window = [_rgb(c["background"]), _rgb(c["background2"])]
    window += [over(c[k], TINT[i], (through(v, light),) * 3) for k in ("background", "background2") for v in (0, 1)]
    glass = [over(c[k], p[i], w) for k, p in (("side", SIDE), ("card", CARD), ("card2", CARD2), ("panel", PANEL))
             for w in window] + [_rgb(solid), _rgb(menu)]
    text = _readable(c["text"], glass, 7.5, light)
    muted = _readable(_readable(c["muted"], glass, 4.9, light), window, 3.6, light)
    accent, accent2 = _readable(accent, glass, 4.7, light), _readable(accent2, glass, 3.2, light)
    inks = [c.get("accent_text", "#FFFFFF"), "#FFFFFF", _tone(c["accent"], 0.06, 0.4)]
    on_accent = next((x for x in inks if min(contrast(_rgb(x), _rgb(a)) for a in (accent, accent2)) >= 4.5),
                     max(inks, key=lambda x: contrast(_rgb(x), _rgb(accent))))
    play = c["play"]
    most = max if not light else min                         # the brightest (darkest) the window gets behind text
    most = most((_bright(x) for x in window))
    ink = text if light else "#FFFFFF"
    result = {
        "light": light, "tint": TINT[i] / 100, "scene": c.get("scene", ""), "most": most,
        "canvas_top": c["background"], "canvas_low": c["background2"],
        "glow": _a(c["glow"], 12 if light else 15), "glow_low": _a(c["glow2"], 8 if light else 10),
        "bg": solid, "menu": menu,                              # dialogs and menus: not see-through
        "side": _a(c["side"], SIDE[i]), "hero_top": _a(c["card"], CARD[i]), "hero_low": _a(c["card2"], CARD2[i]),
        "panel": _a(c["panel"], PANEL[i]),
        "edge": _a(ink, 8 if light else 9), "rim": _a("#FFFFFF", 95 if light else 17),
        "line": _a(ink, 12 if light else 13), "surface_hi": _a(ink, 5 if light else 7),
        "hover": _a(ink, 8 if light else 11), "wave_rest": _a(ink, 17 if light else 20),
        "groove": _a(ink, 13 if light else 14), "off": _a(ink, 25), "disabled_text": _a(muted, 60),
        "text": text, "muted": muted, "error": _readable(c["error"], glass, 4.7, light), "ring": text,
        "accent": accent, "accent_far": accent2, "accent_text": on_accent,
        "chip_on_bg": _a(accent, 13 if light else 17), "chip_on_edge": _a(accent, 45 if light else 55),
        "playing_bg": _a(accent, 10 if light else 12),
        "play": play, "play_ink": max(("#FFFFFF", c["background"] if not light else text),
                                      key=lambda x: contrast(_rgb(x), _rgb(play))),
    }
    result["key"] = (name, light, *map(str, result.values()))   # drawings made for other colours are out of date
    return result


# --- files ---------------------------------------------------------------------------------
_COLOR = re.compile(r"#[0-9a-fA-F]{6}")


def _colors(data: dict, where: str = "") -> dict:
    out = {}
    for key in KEYS:
        if key in data:
            if not isinstance(data[key], str) or not _COLOR.fullmatch(data[key]):
                raise ThemeError(f'"{key}"{where} must be a colour like "#38BDF8".')
            out[key] = data[key].upper()
    return out


def parse(text: str) -> tuple[str, dict]:
    """A theme's name and colours. Whatever it doesn't know, it leaves alone."""
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        raise ThemeError("It isn't written as a theme: a comma or a quote may be missing.") from None
    if not isinstance(data, dict):
        raise ThemeError("It isn't written as a theme.")
    name = data.get("name", "")
    if not isinstance(name, str):
        raise ThemeError('"name" must be text.')
    colors = _colors(data)
    for mode in ("dark", "light"):
        part = data.get(mode, {})
        if not isinstance(part, dict):
            raise ThemeError(f'"{mode}" must be a group of colours.')
        if part := _colors(part, f' in "{mode}"'):
            colors[mode] = part
    if "accent" not in colors:
        both = [colors.get(mode, {}).get("accent") for mode in ("dark", "light")]
        if not any(both):
            raise ThemeError('It needs at least "accent", a colour like "#38BDF8".')
        colors["accent"] = both[0] or both[1]
    if data.get("scene") in SCENES:                          # one that a later version knows: without it
        colors["scene"] = data["scene"]
    return " ".join("".join(ch for ch in name if ch.isprintable()).split())[:40], colors


def read(path: Path, id: str, own: bool) -> Theme:
    try:
        with open(path, "rb") as f:
            raw = f.read(LARGEST + 1)
        if len(raw) > LARGEST:
            raise ThemeError("It is far too large for a theme.")
        name, colors = parse(raw.decode("utf-8-sig"))
    except OSError:
        raise ThemeError("It can't be opened.") from None
    except UnicodeDecodeError:
        raise ThemeError("It isn't a text file.") from None
    return Theme(id, name or path.stem[:40], colors, path if own else None)


@lru_cache(maxsize=1)
def included() -> tuple[Theme, ...]:
    """The app's own themes: the default one first, those that move last."""
    found = [read(p, p.stem, False) for p in sorted((ROOT / "assets" / "themes").glob("*.json"))]
    return tuple(sorted(found, key=lambda t: (t.id != DEFAULT, "scene" in t.colors, t.name)))


def own_folder() -> Path:
    """Beside the settings: %APPDATA%\\Kairoscape\\Sloreba\\themes, ~/.config/Kairoscape/Sloreba/themes."""
    return settings.folder() / NAME / "themes"


def own() -> tuple[list[Theme], list[str]]:
    """Your own themes, and what is wrong with the files that aren't one."""
    themes, wrong = [], []
    try:
        files = sorted(own_folder().glob("*.json"), key=lambda p: p.name.casefold())[:200]
    except OSError:
        files = []
    for path in files:
        try:
            themes.append(read(path, OWN + path.stem, True))
        except ThemeError as exc:
            wrong.append(f"{short(path.name)}: {exc}")
    return themes, wrong


def short(name: str) -> str:
    """A file's name, never so long that it widens a window."""
    return name if len(name) <= 40 else name[:39] + "…"


def find(id: str) -> Theme:
    """The theme chosen last, or the default one if its file is gone or broken."""
    if id.startswith(OWN):
        stem = id[len(OWN):]
        if stem and stem == Path(stem).name:
            try:
                return read(own_folder() / f"{stem}.json", id, True)
            except ThemeError:
                pass
    return next((t for t in included() if t.id == id), included()[0])


def save(name: str, colors: dict, path: Path | None = None) -> Theme:
    """Write one of your own themes: a new file, or over the one it was opened from. Whatever else is
    in that file, such as who made it, stays."""
    name = " ".join(name.split())[:40] or "My theme"
    data = {"name": name, **colors}
    if path is not None:
        try:
            old = json.loads(path.read_text("utf-8-sig"))
        except (OSError, ValueError, RecursionError):
            old = {}                                         # gone or broken since: write it anew
        if isinstance(old, dict):
            for mode in ("dark", "light"):
                group = old.get(mode)
                more = {k: v for k, v in group.items() if k not in KEYS} if isinstance(group, dict) else {}
                if more:
                    data[mode] = data.get(mode, {}) | more
            data |= {k: v for k, v in old.items() if k not in (*KEYS, "name", "dark", "light")}
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    parse(text)
    if path is None:
        folder = own_folder()
        folder.mkdir(parents=True, exist_ok=True)
        stem = re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-") or "theme"
        stem = f"{stem}-theme" if not stem.endswith("theme") else stem      # never a name Windows keeps: "con"
        path = next(p for n in range(1, 10_000)
                    if not (p := folder / (f"{stem}.json" if n == 1 else f"{stem}-{n}.json")).exists())
    file = QtCore.QSaveFile(str(path))                       # all of it or nothing
    if not (file.open(QtCore.QIODevice.OpenModeFlag.WriteOnly) and file.write(text.encode()) >= 0 and file.commit()):
        raise OSError(file.errorString())
    return read(path, OWN + path.stem, True)
