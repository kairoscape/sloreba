"""Sounds you saved yourself, beside the ones that come with the app. In sounds.json beside the settings."""

from __future__ import annotations

import json
import sys

from . import settings
from .dsp import PRESETS, Params
from .places import _write

MOST = 40
LONGEST = 30                             # letters in a name


def _file():
    return settings.folder() / "sounds.json"


def tidy(name: str) -> str:
    """As it can be shown on a button; "" if nothing is left. Never the name of an included sound."""
    name = " ".join("".join(ch for ch in name if ch.isprintable()).split())[:LONGEST].strip()
    taken = {n.casefold() for n in ("Original", "My sound", *PRESETS)}
    return f"{name} 2" if name.casefold() in taken else name


def all() -> dict[str, Params]:
    try:
        saved = json.loads(_file().read_text(encoding="utf-8"))["sounds"]
        found = {tidy(str(name)): settings.sound_from_text(json.dumps(p)) for name, p in saved.items()}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(f"couldn't read your sounds: {exc}", file=sys.stderr)
        return {}
    return {n: p for n, p in list(found.items())[:MOST] if n}


def _store(sounds: dict[str, Params]) -> bool:
    data = {n: json.loads(settings.sound_to_text(p)) for n, p in sounds.items()}
    return _write(_file(), json.dumps({"sounds": data}, indent=1, ensure_ascii=False) + "\n", sure=True)


def keep(name: str, p: Params) -> bool:
    name = tidy(name)
    sounds = all()
    if not name or (name not in sounds and len(sounds) >= MOST):
        return False
    return _store(sounds | {name: p})


def forget(name: str) -> bool:
    return _store({n: p for n, p in all().items() if n != name})
