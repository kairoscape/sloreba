"""What Sloreba remembers between runs: where songs are saved, the sound you last set, the last
folder you opened, and how the player is set up.

Stored in a plain .ini file (not the registry), so it is easy to read and to reset:
  Windows: %APPDATA%\\Kairoscape\\Sloreba.ini     Linux: ~/.config/Kairoscape/Sloreba.ini
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, fields, replace
from pathlib import Path

from PySide6.QtCore import QSettings

from .app import MAKER, NAME
from .audio_io import default_save_dir
from .dsp import PRESETS, Params

_KEY_SAVE_DIR = "save/folder"
_KEY_SOUND = "sound/last"
_KEY_LAST_FOLDER = "play/last_folder"
_KEY_THEME = "look/theme"


def folder() -> Path:
    """Where the settings are, and people's own themes beside them."""
    return Path(_store().fileName()).parent


def _store(name: str = NAME) -> QSettings:
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, MAKER, name)


def adopt_old_settings() -> None:
    """Before version 0.9 the app was called Slowverb: carry its settings over, once."""
    new, old = _store(), _store("Slowverb")
    if not new.allKeys() and old.allKeys():
        for key in old.allKeys():
            new.setValue(key, old.value(key))
        new.sync()
        _cache.clear()


# --- simple values: name -> default. Read with get(), changed with put(). -------------------
_SIMPLE = {
    "play/volume": 1.0,
    "play/shuffle": False,
    "play/repeat": "off",               # "off", "all" or "one"
    "look/colours": "mono",             # a theme (see themes.py); light or dark is look/theme
    "art/folder": "",                   # pictures for songs without a cover
    "art/change": False,                # another one every minute
    "window/close_to_tray": True,
    "window/tray_explained": False,
    "window/size": "",                  # "900x800"
    "window/mini_position": "",         # "x,y"
    "updates/check": "on",              # or "off"
    "updates/last": "",                 # when GitHub last answered, in seconds since 1970
    "updates/found": "",                # the newest version it told us about
    "updates/notes": "",                # what is new in it
    "updates/size": "",                 # bytes to download
    "updates/ran": "",                  # the version that ran last
    "updates/skipped": "",              # a version not to mention again
    "updates/played": "",               # when it closed for an update with music on, in seconds since 1970
}


_cache: dict[str, object] = {}          # asked for many times a second while playing


def get(key: str):
    if key not in _cache:
        _cache[key] = _read(key)
    return _cache[key]


def _read(key: str):
    """The saved value, or the default for a hand-edited, broken one."""
    default = _SIMPLE[key]
    raw = _store().value(key)
    if raw is None:
        return default
    if isinstance(raw, list):                       # Qt reads "10,20" without quotes as a list
        raw = ",".join(map(str, raw))
    raw = str(raw)
    if isinstance(default, bool):
        return {"true": True, "1": True, "false": False, "0": False}.get(raw.lower(), default)
    if isinstance(default, float):                  # all of these go from 0 to 1
        try:
            number = float(raw)
        except ValueError:
            return default
        return number if 0 <= number <= 1 else default
    return raw


def put(key: str, value) -> None:
    value = type(_SIMPLE[key])(value)
    _cache[key] = value
    s = _store()
    s.setValue(key, value)
    s.sync()


def pair(key: str) -> tuple[int, int] | None:
    """Two whole numbers saved as "900x800" or "10,-20"."""
    m = re.fullmatch(r"(-?\d{1,5})[x,](-?\d{1,5})", get(key))
    return (int(m[1]), int(m[2])) if m else None


def save_dir() -> Path:
    """The chosen save folder, or the local default when none is chosen or its drive is gone
    (an unplugged USB disk, say)."""
    value = _store().value(_KEY_SAVE_DIR, "", str)
    if value:
        p = Path(value)
        if p.is_dir() or p.parent.is_dir():          # the folder itself is made on first save
            return p
    return default_save_dir()


def set_save_dir(folder: Path) -> None:
    s = _store()
    s.setValue(_KEY_SAVE_DIR, str(folder))
    s.sync()


# --- the sound -----------------------------------------------------------------------------
# Speed, pitch, reverb, bass and the whole-song effects. Moments are left out: they are placed
# on one song's timeline and mean nothing on the next song.
def sound_to_text(p: Params) -> str:
    d = asdict(p)
    d.pop("moments", None)
    return json.dumps(d, sort_keys=True)


_RANGES = {"speed": (0.5, 2.0), "pitch": (-12.0, 12.0), "reverb": (0.0, 1.0), "bass": (0.0, 1.0)}


def sound_from_text(text: str) -> Params:
    """The sound saved earlier. Unknown or broken values fall back to defaults, never an error."""
    try:
        data = json.loads(text)
        known = {f.name: f.type for f in fields(Params) if f.name != "moments"}
        p = Params()
        for name, value in data.items():
            if name in known and isinstance(value, (bool, int, float)) and not (
                isinstance(value, bool) != isinstance(getattr(p, name), bool)
            ):
                value = type(getattr(p, name))(value)
                if name in _RANGES:
                    if not math.isfinite(value):
                        continue
                    low, high = _RANGES[name]
                    value = min(max(value, low), high)
                p = replace(p, **{name: value})
        return p
    except (ValueError, TypeError, AttributeError, OverflowError):
        return Params()


def last_sound() -> Params:
    """The sound of last time. The very first time it is slowed: that is what people come for."""
    if not _store().allKeys():                       # not only without a sound: then it was left at the original
        set_last_sound(PRESETS["Slowed + Reverb"])
    return sound_from_text(_store().value(_KEY_SOUND, "", str) or "{}")


def set_last_sound(p: Params) -> None:
    s = _store()
    s.setValue(_KEY_SOUND, sound_to_text(p))
    s.sync()


def last_folder() -> str:
    return _store().value(_KEY_LAST_FOLDER, "", str)


def set_last_folder(folder: str) -> None:
    s = _store()
    s.setValue(_KEY_LAST_FOLDER, folder)
    s.sync()


def theme_name() -> str:
    """"light", "dark", or "" to follow Windows' own setting."""
    return _store().value(_KEY_THEME, "", str)


def set_theme_name(name: str) -> None:
    s = _store()
    s.setValue(_KEY_THEME, name)
    s.sync()
