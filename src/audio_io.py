"""Opening songs, finding the music on this computer, and saving the result."""

from __future__ import annotations

import errno
import importlib.util
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np
from pedalboard.io import AudioFile

from .app import NAME
from .compact import Compact
from .dsp import EFFECTS, FxChain, Params
from .stream import Reader, song_times

AUDIO_EXTS = {".mp3", ".flac", ".wav", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wma", ".aiff", ".aif", ".webm"}
EXPORT_PEAK = 10 ** (-1 / 20)     # -1 dBFS: loud, with room for MP3 overshoot
MAX_EXPORT_GAIN = 4.0             # never more than +12 dB of make-up gain


WINDOWS = sys.platform == "win32"
# Keep ffmpeg from flashing a console window when the app runs without one (Sloreba.exe).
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
    """Music/Sloreba, unless Windows moved Music into OneDrive: then the local Music folder in
    the user's home, so saving never uploads anything unless the user picks a synced folder."""
    if is_synced(music, roots):
        return Path.home() / "Music" / "Sloreba"
    return music / "Sloreba"


def search_dirs(save_dir: Path | None = None) -> list[Path]:
    """Where the song list looks: Music, Downloads, and the folder around the save folder
    (so picking D:\\My Music\\Music\\Sloreba also lists D:\\My Music\\Music). Never a whole drive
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


def cloud_only(path: str) -> bool:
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
MAX_SR = 48000                    # higher rates only cost memory and processor time here
LONG_SONG = 20 * 60               # seconds; past this the next song is not decoded ahead

# How much of each extra channel goes into left and right, by channel count (WAV/FLAC order).
_C = 10 ** (-3 / 20)
_DOWNMIX = {
    3: ([1, 0, _C], [0, 1, _C]),
    4: ([1, 0, _C, 0], [0, 1, 0, _C]),
    5: ([1, 0, _C, _C, 0], [0, 1, _C, 0, _C]),
    6: ([1, 0, _C, 0, _C, 0], [0, 1, _C, 0, 0, _C]),
    8: ([1, 0, _C, 0, _C, 0, _C, 0], [0, 1, _C, 0, 0, _C, 0, _C]),
}
# Ogg Vorbis has its own channel order. Where each WAV channel is in it:
_VORBIS = {3: [0, 2, 1], 5: [0, 2, 1, 3, 4], 6: [0, 2, 1, 5, 3, 4], 8: [0, 2, 1, 7, 5, 6, 3, 4]}


class SongError(Exception):
    """Why a song can't be opened or saved, in words meant for the person using the app."""


def load_audio(path: str) -> tuple[np.ndarray, int]:
    """Decode any audio file -> (float32 stereo array (2, N), sample rate up to 48 kHz)."""
    try:
        audio, sr = _decode(path)
        return _fit(audio, sr)
    except MemoryError:
        raise SongError("This one is too long for this computer's memory.") from None


def compact(path: str, audio: np.ndarray) -> np.ndarray | Compact:
    """The song in half the memory, unless its file holds more than 16 bits a sample: then as it is."""
    info = None
    try:
        from mutagen import File as TagFile

        info = getattr(TagFile(path), "info", None)
    except Exception:  # noqa: BLE001 - odd tags
        pass
    bits = getattr(info, "bits_per_sample", 0) or 0
    unsure = not bits and Path(path).suffix.lower() in (".wav", ".flac", ".aif", ".aiff")
    if bits > 16 or unsure or "lossless" in str(getattr(info, "codec_name", "")).lower():
        return audio
    return Compact(audio)


GONE = "The file isn't there right now."       # moved, deleted, or on a disk that isn't connected
_NOT_FOR_PEDALBOARD = {".m4a", ".aac", ".opus", ".webm"}


def _decode(path: str) -> tuple[np.ndarray, int]:
    if not os.path.isfile(path):
        raise SongError(GONE)
    if Path(path).suffix.lower() in _NOT_FOR_PEDALBOARD:
        try:
            if (got := _av_decode(path)) is not None and got[0].shape[1]:
                return got
        except MemoryError:
            raise
        except Exception as exc:  # noqa: BLE001 - the others may still manage
            print(f"_av_decode can't read {path}: {exc}", file=sys.stderr)
    guess = None
    try:
        with AudioFile(path) as f:
            # Some variable-bitrate MP3s don't say how long they are, and would be cut short here.
            exact = getattr(f, "exact_duration_known", True)            # only known while open
            audio, sr = f.read(f.frames), int(f.samplerate)
        order = _VORBIS.get(audio.shape[0]) if Path(path).suffix.lower() in (".ogg", ".oga") else None
        if order is not None:
            audio = audio[order]
        if exact:
            if audio.shape[-1]:
                return audio, sr
        else:
            guess = audio, sr
    except MemoryError:
        raise
    except Exception as exc:  # noqa: BLE001 - formats pedalboard can't read here (m4a, opus...)
        print(f"pedalboard can't read {path}: {exc}", file=sys.stderr)
    for decode in (_av_decode, _ffmpeg_decode):
        try:
            got = decode(path)
        except MemoryError:
            raise
        except Exception as exc:  # noqa: BLE001 - try the next decoder
            print(f"{decode.__name__} can't read {path}: {exc}", file=sys.stderr)
            continue
        if got is not None and got[0].shape[1]:
            return got
    if guess is not None and guess[0].shape[-1]:
        return guess
    ext = Path(path).suffix.lower()
    if ext in {".m4a", ".aac", ".opus", ".webm"} and not can_decode_everything():
        raise SongError(f"Playing {ext} files needs ffmpeg, which isn't on this computer.")
    raise SongError("The file is damaged, or it isn't music.")


def _fit(audio: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
    """Any channel count and sample rate -> stereo at 48 kHz or less."""
    if audio.ndim == 1:
        audio = audio[np.newaxis, :]
    channels = audio.shape[0]
    if channels == 1:
        audio = np.repeat(audio, 2, axis=0)
    elif channels > 2:
        mix = _DOWNMIX.get(channels)
        if mix is None:
            audio = audio[:2]
        else:
            audio = (np.array(mix, np.float32) @ audio).astype(np.float32)
            peak = float(np.abs(audio).max()) if audio.size else 0.0
            if peak > 1:
                audio /= peak
    audio = np.ascontiguousarray(audio, dtype=np.float32)
    return _resample(audio, sr, MAX_SR) if sr > MAX_SR else (audio, sr)


def _resample(audio: np.ndarray, sr: int, to: int) -> tuple[np.ndarray, int]:
    from pedalboard.io import StreamResampler

    rs = StreamResampler(sr, to, 2)
    return np.concatenate([rs.process(audio), rs.process(None)], axis=1), to


def _av_decode(path: str) -> tuple[np.ndarray, int] | None:
    """PyAV (ffmpeg's decoders as a library): in the packaged app, optional from source."""
    try:
        import av
    except ImportError:
        return None
    # Local files only: a playlist dressed up as a song must not reach the network.
    with av.open(os.path.abspath(path), options={"protocol_whitelist": "file"}) as c:
        if not c.streams.audio:
            return None
        stream = c.streams.audio[0]
        sr = min(int(stream.rate or 44100), MAX_SR)
        to_stereo = av.AudioResampler(format="fltp", layout="stereo", rate=sr)
        # The file says how long it is, but it can be wrong: no song has less than 1 kB per second.
        seconds = min((c.duration or 0) / av.time_base, os.path.getsize(path) / 1000)
        song = _Growing(int((seconds + 1) * sr))
        for frame in _frames(c, stream, av.error.FFmpegError):
            for f in to_stereo.resample(frame):
                song.add(f.to_ndarray())
        for f in to_stereo.resample(None):
            song.add(f.to_ndarray())
    return (song.done(), sr) if song.n else None


class _Growing:
    """Stereo sound collected piece by piece in one place. Joining the pieces at the end would take
    twice the memory: more than a gigabyte for half an hour."""

    def __init__(self, room: int) -> None:
        self.n = 0
        self._room = max(room, 1)
        self._all = np.empty(2 * self._room, np.float32)            # all of left, then all of right

    def add(self, piece: np.ndarray) -> None:
        end = self.n + piece.shape[1]
        if end > self._room:
            old, had = self._all, self._room
            self._room = max(end, had + had // 2)
            self._all = np.empty(2 * self._room, np.float32)
            for side in (0, 1):
                self._all[side * self._room:][:self.n] = old[side * had:][:self.n]
        for side in (0, 1):
            self._all[side * self._room + self.n:][:piece.shape[1]] = piece[side]
        self.n = end

    def done(self) -> np.ndarray:
        n, step = self.n, 1 << 16
        for i in range(0, n, step):                                 # close the gap between left and right
            j = min(i + step, n)
            self._all[n + i:n + j] = self._all[self._room + i:self._room + j].copy()
        song = self._all[:2 * n].reshape(2, n)
        return song if n > 0.9 * self._room else song.copy()


def _frames(container, stream, broken):
    """Every piece that can be decoded: one damaged spot shouldn't cost the whole song."""
    packets = container.demux(stream)
    while True:
        try:
            packet = next(packets)
        except StopIteration:
            return
        except broken:                              # cut off here
            packet = None
        try:
            yield from (stream.decode(None) if packet is None else packet.decode())
        except broken:
            pass
        if packet is None:
            return


def _find_ffmpeg() -> str | None:
    """ffmpeg's full path. Unlike shutil.which on Windows, never one lying in the current
    folder: that can be Downloads."""
    name = "ffmpeg.exe" if WINDOWS else "ffmpeg"
    here = os.path.normcase(os.path.abspath(os.getcwd()))
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip('"')
        if not os.path.isabs(folder) or os.path.normcase(os.path.abspath(folder)) == here:
            continue
        path = os.path.join(folder, name)
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def can_decode_everything() -> bool:
    return importlib.util.find_spec("av") is not None or _find_ffmpeg() is not None


def _ffmpeg_decode(path: str, sr: int = 44100) -> tuple[np.ndarray, int] | None:
    ffmpeg = _find_ffmpeg()
    if ffmpeg is None:
        return None
    proc = subprocess.run(
        [ffmpeg, "-v", "error", "-nostdin", "-protocol_whitelist", "file,pipe", "-i", os.path.abspath(path),
         "-vn", "-f", "f32le", "-ac", "2", "-ar", str(sr), "-"],
        capture_output=True,
        **_NO_WINDOW,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(proc.stderr.decode(errors="replace").strip()[:500] or "no audio")
    return np.frombuffer(proc.stdout, np.float32).reshape(-1, 2).T.copy(), sr


def worth_preparing(path: str) -> bool:
    """Decode this song ahead of time? Not if that downloads it from the cloud, or if it is so
    long that two songs in memory would hurt."""
    if cloud_only(path):
        return False
    try:
        from mutagen import File as TagFile

        return float(getattr(getattr(TagFile(path), "info", None), "length", 0) or 0) < LONG_SONG
    except Exception:  # noqa: BLE001 - odd tags say nothing about the audio
        return True


def read_tags(path: str) -> tuple[str, str | None]:
    """(title, artist); the file name when there is no title."""
    title = artist = None
    try:
        from mutagen import File as TagFile

        tags = TagFile(path, easy=True)
        if tags is not None:
            title = (tags.get("title") or [None])[0]
            artist = (tags.get("artist") or [None])[0]
    except Exception:  # noqa: BLE001
        pass
    title = (title or "").strip() or Path(path).stem.strip() or "Untitled"
    return title, (artist or "").strip() or None


# --- folders (albums) ----------------------------------------------------------------------
def _natural_key(path: Path, root: Path) -> list:
    """'2 Song' before '10 Song', case ignored, subfolders (CD1, CD2) in order."""
    rel = str(path.relative_to(root)).casefold()
    return [int(t) if t.isdecimal() else t for t in re.split(r"(\d+)", rel)]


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


def spot(songs: list[str], song: str, folder: str) -> int:
    """Where a song is in its folder's list. If it is gone: the one that comes after it."""
    if song in songs:
        return songs.index(song)
    try:
        key = _natural_key(Path(song), Path(folder))
        return next((i for i, p in enumerate(songs) if _natural_key(Path(p), Path(folder)) > key), 0)
    except (ValueError, TypeError):                  # another folder, or names that can't be compared
        return 0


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
                    if cloud_only(path):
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
    base = re.sub(r"[\\/:*?\"<>|\x00-\x1f\x7f]", "_", source.strip())
    base = re.sub(r"\s+", " ", base).strip()[:80]
    base = base.encode()[:150].decode(errors="ignore").strip() or "audio"   # names are limited in bytes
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
    audio: np.ndarray | Compact,
    sr: int,
    p: Params,
    progress: Callable[[float], None] | None = None,
    cancelled: Callable[[], bool] = lambda: False,
    block: int = 8192,
) -> np.ndarray | None:
    """The whole song through the same chain as live playback. None if cancelled."""
    reader = Reader(audio, sr, p, 0)
    fx = FxChain(sr, p)
    # Let the reverb ring out, plus the limiter's lookahead.
    tail_len = fx.latency + (int(sr * 2.5) if p.reverb > 0 else 0)
    song = _Growing(int(audio.shape[1] / p.speed) + tail_len + 2 * block)
    while not reader.done:
        if cancelled():
            return None
        start = reader.position
        y = reader.pull(block)
        song.add(fx.process(y, song_times(start, reader.position, block, sr) if p.moments else None))
        if progress:
            progress(reader.position / max(1, audio.shape[1]))
    song.add(fx.process(np.zeros((2, tail_len), np.float32)))
    out = song.done()[:, fx.latency:]

    # Trim trailing silence (the zero padding after the end, quiet reverb tail). Piece by piece: the
    # whole song at once would need its memory all over again.
    end, peak, step = 0, 0.0, 1 << 16
    for i in range(0, out.shape[1], step):
        level = np.abs(out[:, i:i + step]).max(axis=0)
        loud = np.flatnonzero(level > 10 ** (-70 / 20))
        if len(loud):
            end, peak = i + int(loud[-1]) + 1, max(peak, float(level[loud].max()))
    out = out[:, :end]

    # Bring it up to full loudness: the live chain leaves headroom so the limiter rarely
    # works; offline we know the true peak, so a plain gain restores level without distortion.
    if peak > 0:
        out *= min(EXPORT_PEAK / peak, MAX_EXPORT_GAIN)
    return out


def save_mp3(
    audio: np.ndarray,
    sr: int,
    path: Path,
    title: str = "",
    artist: str | None = None,
    cancelled: Callable[[], bool] = lambda: False,
) -> bool:
    """False (and no file) if cancelled. The file only gets its real name once it is complete."""
    if sr not in _MP3_RATES:
        audio, sr = _resample(audio, sr, MAX_SR)
    tmp = path.with_name(f".{path.stem}{_PART}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        open(tmp, "wb").close()                     # says why if it can't; AudioFile doesn't
        with AudioFile(str(tmp), "w", samplerate=sr, num_channels=2, quality="320K") as f:
            for i in range(0, audio.shape[1], sr * 5):
                if cancelled():
                    break
                f.write(audio[:, i:i + sr * 5])
        if cancelled():
            return False
        _write_tags(tmp, title, artist)
        tmp.replace(path)
        return True
    except PermissionError:
        raise SongError(f"Windows won't let {NAME} write to {path.parent}. Pick another folder."
                        if WINDOWS else f"{path.parent} is read-only. Pick another folder.") from None
    except OSError as exc:
        if exc.errno == errno.ENOSPC or getattr(exc, "winerror", 0) == 112:
            raise SongError("The disk is full.") from None
        raise SongError(f"The folder {path.parent} can't be written to. Pick another folder.") from exc
    except (RuntimeError, ValueError) as exc:       # the MP3 writer stopped half way
        raise SongError("The song couldn't be written. The disk may be full.") from exc
    finally:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass


_PART = ".part.mp3"
_MP3_RATES = (8000, 11025, 16000, 22050, 24000, 32000, 44100, 48000)


def _write_tags(path: Path, title: str, artist: str | None) -> None:
    try:
        from mutagen.easyid3 import EasyID3

        tags = EasyID3()
        if title:
            tags["title"] = title
        if artist:
            tags["artist"] = artist
        tags.save(str(path))
    except Exception as exc:  # noqa: BLE001 - a song without tags is still a song
        print(f"couldn't write tags: {exc}", file=sys.stderr)


def clean_leftovers(folder: Path, older_than: float = 3600) -> None:
    """Remove half-written files from a save that was cut off (power cut, crash)."""
    try:
        for p in folder.glob(f".*{_PART}"):
            if time.time() - p.stat().st_mtime > older_than:
                p.unlink()
    except OSError:
        pass
