"""The words of a song: from a file you choose, pasted, beside the song (Song.lrc) or inside its file.

What you give a song yourself is kept in the folder "lyrics" beside the settings, found by the song's name, artist
and length, so it stays with the song when the file moves. Nothing is fetched and nothing is sent.
"""

from __future__ import annotations

import hashlib
import re
from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path

from . import settings
from .app import NAME
from .places import _write

LARGEST = 512 * 1024                     # bytes; the words of a song are a few thousand
KINDS = (".lrc", ".txt")

_TIME = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?]")
_WORD = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>")                    # some files time every word
_ABOUT = re.compile(r"\[([A-Za-z#]+):(.*)]")                                # [ar:Artist], [offset:200]


@dataclass(frozen=True)
class Verse:
    at: float | None                     # when it is sung, in seconds of the song as it is in the file
    text: str


@dataclass(frozen=True)
class Lyrics:
    lines: tuple[Verse, ...]
    timed: bool                          # they say when each line is sung

    def at(self, seconds: float) -> int:
        """The line that is sung now; -1 before the first."""
        return bisect_right([v.at for v in self.lines], seconds) - 1 if self.timed else -1


def parse(text: str) -> Lyrics | None:
    """From an .lrc file or plain text. None: there are no words in it."""
    if "\0" in text:                                         # some other kind of file
        return None
    early, timed, plain = 0.0, [], []
    for raw in text.removeprefix("\ufeff").splitlines():
        line = raw.strip()
        about = _ABOUT.fullmatch(line)
        if about and not _TIME.fullmatch(line):
            if about[1].lower() == "offset":
                try:
                    early = float(about[2]) / 1000
                except ValueError:
                    pass
                early = early if abs(early) < 3600 else 0.0  # also not "nan"
            continue
        times = []                                           # a chorus may have several
        while found := _TIME.match(line):
            times.append(int(found[1]) * 60 + int(found[2]) + float(f"0.{found[3] or 0}"))
            line = line[found.end():].lstrip()
        line = _WORD.sub("", line).strip()
        timed += [Verse(t, line) for t in times]
        if line or (plain and plain[-1]):
            plain.append(line)
    if sum(bool(v.text) for v in timed) > 1:
        return Lyrics(tuple(sorted((Verse(max(0.0, v.at - early), v.text) for v in timed), key=lambda v: v.at)), True)
    while plain and not plain[-1]:
        plain.pop()
    return Lyrics(tuple(Verse(None, x) for x in plain), False) if plain else None


def decode(data: bytes) -> str:
    """As text, however it was written down."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp1252", "replace")


def read(path: str | Path) -> str | None:
    """What is in this file. None: it can't be read, or there are no words in it."""
    try:
        with open(path, "rb") as f:
            data = f.read(LARGEST + 1)
    except OSError:
        return None
    text = decode(data)
    return text if len(data) <= LARGEST and parse(text) is not None else None


# --- of a song -----------------------------------------------------------------------------
def _file(title: str, artist: str | None, seconds: float) -> Path:
    mark = f"{title.casefold()}\n{(artist or '').casefold()}\n{round(seconds)}"
    name = hashlib.sha256(mark.encode("utf-8", "surrogatepass")).hexdigest()[:32]
    return settings.folder() / NAME / "lyrics" / f"{name}.txt"


def of(path: str, title: str, artist: str | None, seconds: float) -> tuple[Lyrics | None, bool]:
    """A song's words, and whether you gave them to it yourself. For a background thread."""
    if (mine := read(_file(title, artist, seconds))) is not None:
        return parse(mine), True
    beside = Path(path)
    for file in (beside.with_suffix(".lrc"), Path(f"{path}.lrc")):
        if (text := read(file)) is not None:
            return parse(text), False
    return _inside(path), False


def _inside(path: str) -> Lyrics | None:
    """The words in the song's own file."""
    try:
        from mutagen import File as TagFile

        tags = getattr(TagFile(path), "tags", None)
        if tags is None:
            return None
        if hasattr(tags, "getall"):                                         # ID3
            found = [t.text for t in tags.getall("USLT")]
        else:
            found = []
            for key in ("LYRICS", "UNSYNCEDLYRICS", "SYNCEDLYRICS", "\xa9lyr", "WM/Lyrics"):
                try:
                    found += [str(x) for x in tags.get(key) or []]
                except (KeyError, ValueError):                              # a kind of tag that can't have this name
                    continue
        words = [w for w in (parse(str(t)[:LARGEST]) for t in found) if w is not None]
    except Exception:  # noqa: BLE001        whatever is wrong with the tags, the song still plays
        return None
    return next((w for w in words if w.timed), words[0] if words else None)


def keep(title: str, artist: str | None, seconds: float, text: str) -> bool:
    """Give a song its words. False: there are none in this text, or they couldn't be written down."""
    if len(text) > LARGEST or parse(text) is None:
        return False
    return _write(_file(title, artist, seconds), text)


def remove(title: str, artist: str | None, seconds: float) -> None:
    try:
        _file(title, artist, seconds).unlink(missing_ok=True)
    except OSError:
        pass
