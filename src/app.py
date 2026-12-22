"""Names used across the app, in one place."""

from __future__ import annotations

import sys
from pathlib import Path

from . import __version__

NAME = "Sloreba"
SLUG = "sloreba"
MAKER = "Kairoscape"
VERSION = __version__
TAGLINE = "Slowed, reverb and bass for the songs you already have."
URL = "https://github.com/kairoscape/sloreba"

# In the packaged app (PyInstaller) files sit next to the unpacked code, not in the repo.
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
ICON = ROOT / "assets" / "sloreba.svg"
