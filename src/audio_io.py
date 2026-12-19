"""Opening songs, finding the music on this computer, and saving the result."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
from pedalboard.io import AudioFile

from .dsp import EFFECTS, FxChain, Params
from .stream import Reader, song_times

AUDIO_EXTS = {".mp3", ".flac", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wma", ".aiff", ".aif", ".webm"}
EXPORT_PEAK = 10 ** (-1 / 20)     # -1 dBFS: loud, with room for MP3 overshoot
MAX_EXPORT_GAIN = 4.0             # never more than +12 dB of make-up gain


WINDOWS = sys.platform == "win32"
# Keep ffmpeg from flashing a console window when the app runs without one (Slowverb.exe).
_NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def _user_dir(name: str, fallback: str) -> Path:
    """The user's Music / Downloads folder, wherever they moved it (OneDrive, another drive)."""
    if WINDOWS:
        from PySide6.QtCore import QStandardPaths  # works without a QApplication

        kind = {"MUSIC": QStandardPaths.MusicLocation, "DOWNLOAD": QStandardPaths.DownloadLocation}[name]
        p = Path(QStandardPaths.writableLocation(kind))
        return p if str(p) and p != Path.home() else Path.home() / fallback
    try:
        out = subprocess.run(["xdg-user-dir", name], capture_output=True, text=True, timeout=2)
        p = Path(out.stdout.strip())
        if out.returncode == 0 and p.is_dir() and p != Path.home():
            return p
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / fallback


MUSIC_DIR = _user_dir("MUSIC", "Music")
SEARCH_DIRS = [MUSIC_DIR, _user_dir("DOWNLOAD", "Downloads")]

# Windows attributes of a file that is only in the cloud: opening or reading it downloads it.
_CLOUD_ONLY = 0x1000 | 0x40000 | 0x400000    # OFFLINE | RECALL_ON_OPEN | RECALL_ON_DATA_ACCESS


def _cloud_roots() -> list[Path]:
    """Folders a sync app uploads (OneDrive, set by Windows in these variables)."""
    names = ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")
    return [Path(v) for n in names if (v := os.environ.get(n))]


def is_synced(path: Path, roots: list[Path] | None = None) -> bool:
    """True if files saved here would be uploaded to the cloud."""
    roots = _cloud_roots() if roots is None else roots
    p = Path(os.path.abspath(path))
    return any(p == r or r in p.parents for r in (Path(os.path.abspath(r)) for r in roots))


def default_save_dir(music: Path = MUSIC_DIR, roots: list[Path] | None = None) -> Path:
    """Music/Slowverb, unless Windows moved Music into OneDrive: then the local Music folder in
    the user's home, so saving never uploads anything unless the user picks a synced folder."""
    if is_synced(music, roots):
        return Path.home() / "Music" / "Slowverb"
    return music / "Slowverb"


def search_dirs(save_dir: Path | None = None) -> list[Path]:
    """Where the song list looks: Music, Downloads, and the folder around the save folder
    (so picking D:\\My Music\\Music\\Slowverb also lists D:\\My Music\\Music). Never a whole drive
    or the whole home folder."""
    dirs = list(SEARCH_DIRS)
    if save_dir is not None:
        around = Path(os.path.abspath(save_dir)).parent
        if around != Path(around.anchor) and around != Path.home():
            dirs.append(around)
    out: list[Path] = []
    for d in dirs:                                   # drop repeats and folders inside another
        d = Path(os.path.abspath(d))
        if not any(d == o or o in d.parents for o in out):
            out = [o for o in out if d not in o.parents] + [d]
    return out


def _cloud_only(path: str) -> bool:
    if not WINDOWS:
        return False
    try:
        return bool(os.stat(path).st_file_attributes & _CLOUD_ONLY)
    except OSError:
        return False


def pretty_dir(path: Path | str) -> str:
    """A folder as people say it: '~/Music' on Linux, 'Music' on Windows."""
    s, home = str(path), str(Path.home())
    if s.lower().startswith(home.lower()):
        rest = s[len(home):].lstrip("\\/")
        return (rest or s) if WINDOWS else "~" + s[len(home):]
    return s


# --- loading -------------------------------------------------------------------------------
def load_audio(path: str) -> tuple[np.ndarray, int]:
    """Decode any audio file -> (float32 stereo array (2, N), sample rate)."""
    try:
        with AudioFile(path) as f:
            audio = f.read(f.frames)
            sr = int(f.samplerate)
    except Exception:  # noqa: BLE001 — formats pedalboard can't read here (m4a, opus...)
        audio, sr = _ffmpeg_decode(path)
    if audio.ndim == 1:
        audio = audio[np.newaxis, :]
    if audio.shape[0] == 1:
        audio = np.repeat(audio, 2, axis=0)
    elif audio.shape[0] > 2:
        audio = audio[:2]
    return np.ascontiguousarray(audio, dtype=np.float32), sr


def _ffmpeg_decode(path: str, sr: int = 44100) -> tuple[np.ndarray, int]:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("This file type needs ffmpeg, which isn't installed.")
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", path, "-vn", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
        capture_output=True,
        **_NO_WINDOW,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip() or "Couldn't read this file.")
    return np.frombuffer(proc.stdout, np.float32).reshape(-1, 2).T.copy(), sr


# --- folders (albums) ----------------------------------------------------------------------
def _natural_key(path: Path, root: Path) -> list:
    """'2 Song' before '10 Song', case ignored, subfolders (CD1, CD2) in order."""
    rel = str(path.relative_to(root)).casefold()
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", rel)]


def folder_songs(folder: str | Path, recursive: bool = True) -> list[str]:
    """Every audio file in a folder (and its subfolders), in track order. Hidden ones are skipped."""
    root = Path(folder)
    found: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".")] if recursive else []
        found += [Path(dirpath) / n for n in filenames
                  if Path(n).suffix.lower() in AUDIO_EXTS and not n.startswith(".")]
    found.sort(key=lambda p: _natural_key(p, root))
    return [str(p) for p in found]


# --- library -------------------------------------------------------------------------------
@dataclass
class Song:
    path: str
    title: str
    artist: str | None
    seconds: float


def scan_library(dirs: list[Path] | None = None) -> list[Song]:
    """Audio files under the search folders (Music, Downloads...), sorted by title.

    Files that are only in OneDrive are listed by file name without reading their tags:
    reading them would download every song in the cloud. One downloads when it is opened."""
    from mutagen import File as TagFile  # lazy: only needed here

    songs: list[Song] = []
    seen: set[str] = set()
    for root in SEARCH_DIRS if dirs is None else dirs:
        if not root.is_dir():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if Path(name).suffix.lower() not in AUDIO_EXTS:
                    continue
                path = os.path.join(dirpath, name)
                real = os.path.realpath(path)
                if real in seen:
                    continue
                seen.add(real)
                title, artist, seconds = None, None, 0.0
                try:
                    if _cloud_only(path):
                        raise LookupError("cloud-only: don't download it just for tags")
                    tags = TagFile(path, easy=True)
                    if tags is not None:
                        seconds = float(getattr(tags.info, "length", 0) or 0)
                        title = (tags.get("title") or [None])[0]
                        artist = (tags.get("artist") or [None])[0]
                except Exception:  # noqa: BLE001 — unreadable tags: fall back to file name
                    pass
                title = (title or "").strip() or Path(name).stem.strip() or name
                artist = (artist or "").strip() or None
                songs.append(Song(path, title, artist, seconds))
    songs.sort(key=lambda s: s.title.casefold())
    return songs


# --- export --------------------------------------------------------------------------------
def export_name(source: str, p: Params) -> str:
    """'Song (0.85x reverb bass).mp3' — safe for any file system."""
    base = re.sub(r"[\\/:*?\"<>|]", "_", source.strip())
    base = re.sub(r"\s+", " ", base).strip()[:80] or "audio"
    tags = []
    if abs(p.speed - 1) > 1e-3:
        tags.append(f"{p.speed:.2f}x")
    if p.pitch:
        tags.append(f"{p.pitch:+.0f}st")
    if p.reverb > 0:
        tags.append("reverb")
    if p.bass > 0:
        tags.append("bass")
    used = {m.effect for m in p.moments}
    for key in EFFECTS:
        if getattr(p, key) or key in used:
            tags.append("8D" if key == "eightd" else key)
    return f"{base} ({' '.join(tags) or 'remix'}).mp3"


def unique_path(folder: Path, name: str) -> Path:
    path = folder / name
    stem, ext = path.stem, path.suffix
    i = 2
    while path.exists():
        path = folder / f"{stem} {i}{ext}"
        i += 1
    return path


def render(
    audio: np.ndarray,
    sr: int,
    p: Params,
    progress: Callable[[float], None] | None = None,
    cancelled: Callable[[], bool] = lambda: False,
    block: int = 8192,
) -> np.ndarray | None:
    """The whole song through the same chain as live playback. None if cancelled."""
    reader = Reader(audio, sr, p, 0)
    fx = FxChain(sr, p)
    chunks = []
    while not reader.done:
        if cancelled():
            return None
        start = reader.position
        y = reader.pull(block)
        chunks.append(fx.process(y, song_times(start, reader.position, block, sr) if p.moments else None))
        if progress:
            progress(reader.position / max(1, audio.shape[1]))
    # Let the reverb ring out, plus the limiter's lookahead.
    tail_len = fx.latency + (int(sr * 2.5) if p.reverb > 0 else 0)
    chunks.append(fx.process(np.zeros((2, tail_len), np.float32)))
    out = np.concatenate(chunks, axis=1)[:, fx.latency:]

    # Trim trailing silence (the zero padding after the end, quiet reverb tail).
    loud = np.nonzero(np.abs(out).max(axis=0) > 10 ** (-70 / 20))[0]
    out = out[:, : (loud[-1] + 1 if len(loud) else 0)]

    # Bring it up to full loudness: the live chain leaves headroom so the limiter rarely
    # works; offline we know the true peak, so a plain gain restores level without distortion.
    peak = float(np.abs(out).max()) if out.size else 0.0
    if peak > 0:
        out *= min(EXPORT_PEAK / peak, MAX_EXPORT_GAIN)
    return out


def save_mp3(audio: np.ndarray, sr: int, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if sr > 48000:                                  # MP3 tops out at 48 kHz
        from pedalboard.io import StreamResampler

        rs = StreamResampler(sr, 48000, 2)
        audio = np.concatenate([rs.process(audio), rs.process(None)], axis=1)
        sr = 48000
    tmp = path.with_name(f".{path.stem}.part.mp3")
    try:
        with AudioFile(str(tmp), "w", samplerate=sr, num_channels=2, quality="320K") as f:
            f.write(audio)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
