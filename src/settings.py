"""What Slowverb remembers between runs: where songs are saved, the sound you last set, and the
last folder you opened.

Stored in a plain .ini file (not the registry), so it is easy to read and to reset:
  Windows: %APPDATA%\\Kairoscape\\Slowverb.ini     Linux: ~/.config/Kairoscape/Slowverb.ini
"""

from __future__ import annotations

import json
from dataclasses import asdict, fields, replace
from pathlib import Path

from PySide6.QtCore import QSettings

from .audio_io import default_save_dir
from .dsp import Params

_KEY_SAVE_DIR = "save/folder"
_KEY_SOUND = "sound/last"
_KEY_LAST_FOLDER = "play/last_folder"
_KEY_THEME = "look/theme"


def _store() -> QSettings:
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "Kairoscape", "Slowverb")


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
