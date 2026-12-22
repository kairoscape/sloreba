"""What Sloreba remembers between runs: where songs are saved, the sound you last set, the last
folder you opened, and how the player is set up.

Stored in a plain .ini file (not the registry), so it is easy to read and to reset:
  Windows: %APPDATA%\\Kairoscape\\Sloreba.ini     Linux: ~/.config/Kairoscape/Sloreba.ini
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, fields, replace
from pathlib import Path

from PySide6.QtCore import QSettings

from .app import MAKER, NAME
from .audio_io import default_save_dir
from .dsp import Params

_KEY_SAVE_DIR = "save/folder"
_KEY_SOUND = "sound/last"
_KEY_LAST_FOLDER = "play/last_folder"
_KEY_THEME = "look/theme"


def _store(name: str = NAME) -> QSettings:
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, MAKER, name)


def adopt_old_settings() -> None:
    """Before version 0.9 the app was called Slowverb: carry its settings over, once."""
    new, old = _store(), _store("Slowverb")
    if not new.allKeys() and old.allKeys():
        for key in old.allKeys():
            new.setValue(key, old.value(key))
        new.sync()


# --- simple values: name -> default. Read with get(), changed with put(). -------------------
_SIMPLE = {
    "play/volume": 1.0,
    "play/shuffle": False,
    "play/repeat": "off",               # "off", "all" or "one"
    "window/close_to_tray": True,
    "window/tray_explained": False,
    "window/size": "",                  # "900x800"
    "window/mini_position": "",         # "x,y"
}


def get(key: str):
    default = _SIMPLE[key]
    try:
        return _store().value(key, default, type(default))
    except (TypeError, ValueError, SystemError):    # a hand-edited, broken value
        return default


def put(key: str, value) -> None:
    s = _store()
    s.setValue(key, type(_SIMPLE[key])(value))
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
                p = replace(p, **{name: type(getattr(p, name))(value)})
        return p
    except (ValueError, TypeError, AttributeError):
        return Params()


def last_sound() -> Params:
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
