"""Where you were, and the songs you like. Only paths are kept, never copies of songs.

A few small files beside the settings, all plain text:
  places.json        the last folders played, and the song and second each one stopped at
  favourites.m3u8    an ordinary playlist, which other players can open too
  Sloreba/playlists  your own playlists, the same kind of file

A file or folder that isn't there (deleted, or on a disk that isn't connected) stays in them: it may come back.
"""

from __future__ import annotations

import json
import math
import os
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from . import settings
from .app import NAME

MOST = 8                                        # folders remembered


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path)) if path else ""


def _write(path: Path, text: str, sure: bool = False) -> bool:
    """All of it or nothing. sure: wait until it is really on the disk, in case the power goes."""
    part = path.with_name(path.name + ".part")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(part, "w", encoding="utf-8", errors="surrogateescape", newline="\n") as f:
            f.write(text)
            if sure:
                f.flush()
                os.fsync(f.fileno())
        part.replace(path)
        return True
    except OSError as exc:
        print(f"couldn't write {path}: {exc}", file=sys.stderr)
        return False


# --- folders -------------------------------------------------------------------------------
@dataclass(frozen=True)
class Place:
    """Something being played, and how far it got."""

    folder: str                                 # "" is the favourites; or a playlist's file
    whole: bool = True                          # opened as a folder, with the folders in it; or one song's album
    song: str = ""
    at: float = 0.0                             # seconds into the song, at its own speed


class Places:
    """The last places played, the newest first."""

    def __init__(self) -> None:
        self._file = settings.folder() / "places.json"
        self._cleared: list[Place] = []
        self._list = self._read()

    def _read(self) -> list[Place]:
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))["recent"]
        except FileNotFoundError:
            before = settings.last_folder()     # versions before 0.12 only kept this
            return [Place(before)] if before else []
        except (OSError, ValueError, KeyError, TypeError):
            return []
        found: list[Place] = []
        for one in saved if isinstance(saved, list) else []:
            try:
                p = Place(str(one["folder"]), bool(one["whole"]), str(one["song"]), float(one["at"]))
            except (KeyError, TypeError, ValueError):
                continue                        # edited by hand, and broken
            if not (math.isfinite(p.at) and p.at >= 0):
                p = replace(p, at=0.0)
            if all(_key(p.folder) != _key(q.folder) for q in found):
                found.append(p)
        return found

    def all(self) -> list[Place]:
        return list(self._list)

    def folders(self) -> list[Place]:
        return [p for p in self._list if p.folder]

    def get(self, folder: str) -> Place | None:
        return next((p for p in self._list if _key(p.folder) == _key(folder)), None)

    def remember(self, place: Place) -> None:
        if self._list and self._list[0] == place:
            return
        others = [p for p in self._list if _key(p.folder) != _key(place.folder)]
        kept = [p for p in others if p.folder][:MOST - bool(place.folder)]
        self._store([place] + [p for p in others if not p.folder or p in kept])

    def forget(self, folder: str) -> None:
        self._store([p for p in self._list if _key(p.folder) != _key(folder)])

    # Clearing can be undone until Sloreba is closed.
    def clear(self, but: str) -> None:
        """Forget every folder except the one being played."""
        self._cleared = [p for p in self.folders() if _key(p.folder) != _key(but)]
        self._store([p for p in self._list if p not in self._cleared])

    def can_bring_back(self) -> bool:
        return bool(self._cleared)

    def bring_back(self) -> None:
        have = {_key(p.folder) for p in self._list}
        back, self._cleared = [p for p in self._cleared if _key(p.folder) not in have], []
        self._store(self._list + back[:max(0, MOST - len(self.folders()))])

    def _store(self, new: list[Place]) -> None:
        self._list = new
        _write(self._file, json.dumps({"recent": [asdict(p) for p in new]}, indent=1) + "\n")


# --- favourites ----------------------------------------------------------------------------
class Favourites:
    def __init__(self) -> None:
        self._file = settings.folder() / "favourites.m3u8"
        self._readable = True
        self._list: list[str] = []
        try:
            text = self._file.read_text(encoding="utf-8-sig", errors="surrogateescape")
            lines = [line.rstrip("\r") for line in text.split("\n")]
            self._list = list({_key(p): p for p in lines if os.path.isabs(p)}.values())
        except FileNotFoundError:
            pass
        except OSError as exc:                  # there, but it can't be read now: never write over it
            self._readable = False
            print(f"couldn't read {self._file}: {exc}", file=sys.stderr)
        self._keys = {_key(p) for p in self._list}
        self._was_at: dict[str, int] = {}       # taken out a moment ago: goes back to the same spot

    def __len__(self) -> int:
        return len(self._list)

    def __contains__(self, path: str) -> bool:
        return _key(path) in self._keys

    def paths(self) -> list[str]:
        return list(self._list)

    def toggle(self, path: str) -> bool:
        """Put a song in or take it out. False if that couldn't be saved; then nothing has changed."""
        path, key = os.path.abspath(path), _key(path)
        if not self._readable or "\n" in path or "\r" in path:
            return False
        new = list(self._list)
        if key in self._keys:
            at = next(i for i, p in enumerate(new) if _key(p) == key)
            del new[at]
            was = {**self._was_at, key: at}
        else:
            was = dict(self._was_at)
            new.insert(was.pop(key, len(new)), path)
        if not _write(self._file, "\n".join(["#EXTM3U", *new]) + "\n", sure=True):
            return False
        self._list, self._was_at = new, was
        self._keys = {_key(p) for p in new}
        return True


# --- playlists -----------------------------------------------------------------------------
LISTS = (".m3u8", ".m3u")


def is_list(path: str) -> bool:
    return path.lower().endswith(LISTS)


def lists_folder() -> Path:
    return settings.folder() / NAME / "playlists"


def my_lists() -> list[str]:
    """Your own playlists, by name."""
    try:
        return [str(p) for p in sorted(lists_folder().glob("*.m3u8"), key=lambda p: p.stem.casefold())]
    except OSError:
        return []


def is_mine(path: str) -> bool:
    return is_list(path) and _key(os.path.dirname(path)) == _key(str(lists_folder()))


def songs_of(path: str) -> list[str] | None:
    """The songs in a playlist, from Sloreba or another player. None: it can't be read."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", "replace") if path.lower().endswith(".m3u") else data.decode("utf-8", "surrogateescape")
    top = os.path.dirname(os.path.abspath(path))
    lines = [line.strip("\r") for line in text.split("\n")]
    songs = [os.path.normpath(os.path.join(top, x)) for x in lines if x.strip() and not x.startswith("#") and "://" not in x]
    return list({_key(p): p for p in songs}.values())


def store_list(path: str, songs: list[str]) -> bool:
    if any("\n" in p or "\r" in p for p in songs):
        return False
    return _write(Path(path), "\n".join(["#EXTM3U", *songs]) + "\n", sure=True)


def new_list(name: str, songs: list[str]) -> str:
    """Its file, or "" if it couldn't be made. Never over one that is there."""
    name = "".join(" " if ch in '<>:"/\\|?*' or not ch.isprintable() else ch for ch in name)
    name = " ".join(name.split())[:60].strip(" .") or "Playlist"
    if name.split(".")[0].upper() in {"CON", "PRN", "AUX", "NUL", *(f"{d}{n}" for d in ("COM", "LPT") for n in range(1, 10))}:
        name = f"{name} list"                   # names Windows keeps for itself
    have = {Path(p).stem.casefold() for p in my_lists()}
    free = next(n for n in (name, *(f"{name} {i}" for i in range(2, 10_000))) if n.casefold() not in have)
    path = str(lists_folder() / f"{free}.m3u8")
    return path if store_list(path, songs) else ""


def missing(paths: list[str]) -> frozenset[str]:
    """Which of these files aren't there now. Can take long for a network disk: not on the window's thread."""
    return frozenset(p for p in paths if not os.path.isfile(p))
