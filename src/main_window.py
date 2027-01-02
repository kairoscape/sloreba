"""Sloreba's one screen.

SCREEN CONTRACT
- USER: someone at their computer with headphones on, wanting a slowed + reverb version of a
  song they already have.
- JOB: pick a song, find the sound by ear, save it.
- LOOK: the song's cover fills the window, right up to the top edge, and the ring around the song is a lens on it
  (see art.py). Black and white unless you choose a theme. No title bar and no app name.
- SEE FIRST: the picture in the ring, the song's title and the big play button, all in the middle (before a song is
  picked: the snail and the "Choose a song" button).
- GLANCE: the sound presets, and the three core sliders (Speed, Reverb, Bass).
- ON TAP: the words of the song, in place of everything but the play buttons. "+ Add effect" drops an effect on part
  of the song (a "moment"); a wave to place it by and its timing editor only appear then. "More" — pitch,
  keep-original-pitch, whole-song Underwater / Telephone / 8D. Playlists and the sleep timer, behind the dots.
- OFF SCREEN: sample rates, buffer sizes, limiter and engine details.
- QUIET, along the top: another song, folders and playlists, light or dark, and the settings (themes).
- QUIET, beside play: shuffle, repeat, lyrics, favourite and volume. The same controls are in the tray and on the
  keyboard's media keys.
- PRIMARY ACTION: "Save song" (the only filled button once a song is loaded), always in reach at the
  bottom. Beside it, a quiet "Saves to <folder> · Change"; the folder is local by default, never OneDrive.
"""

from __future__ import annotations

import os
import random
import re
import sys
import time
import traceback
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from . import art, cover, lyrics, places, scenes, settings, sounds, themes
from .about import AboutDialog
from .app import NAME
from .audio_io import (
    AUDIO_EXTS, GONE, WINDOWS, Song, SongError, clean_leftovers, compact, export_name, folder_songs, is_synced,
    load_audio, pretty_dir, read_tags, render, save_mp3, scan_library, search_dirs, spot, unique_path,
    worth_preparing,
)
from .dsp import DEFAULT_FADE, EFFECTS, PRESETS, Moment, Params
from .frame import STRIP, GlassWindow, WindowButtons, keep_small, title_bar_dark
from .linux import LINUX, give_back_memory
from .media_keys import MediaKeys
from .mpris import LOOPS, MediaControls
from .mini import MiniPlayer
from .places import Place
from .player import Player
from .settings import (
    last_folder, last_sound, save_dir, set_last_folder, set_last_sound, set_save_dir, set_theme_name,
    theme_name,
)
from .settings_window import SettingsDialog
from .stage import LyricsView, Ring, SnailPicture
from .themes import Theme
from .tray import Tray
from .update_screen import UpdateCard, UpdateDialog
from .updates import Updates
from .widgets import (
    C, ElidedLabel, FlowLayout, IconButton, MomentLane, MoreButton, Panel, PlayButton, SidePanel,
    SkipButton, SliderRow, TimeEdit, Toggle, TrackList, VolumeButton, Waveform, current_style, draw_icon, loudness,
    plain, run, set_role, set_theme, soft_menu, tip,
)

TRACK_NUMBER = re.compile(r"^\s*\d{1,3}\s*[-._)]?\s+(?=\S)")       # "03 - " before a song's name
NEW_MOMENT_SECONDS = 15.0      # heard length of a freshly added moment
SIDEBAR_FROM = 760             # window width from which the album list fits
COLUMN = 660                   # on a wide window the player stays this wide, in the middle
SEARCH_FROM = 12               # songs in a list from which it can be searched
SLEEP = (15, 30, 60)           # minutes the sleep timer offers
KEEP_EVERY = 30.0              # seconds between notes of how far the song is, in case of a power cut
SETTLE = 2.0                   # seconds a moving background goes on without music: to be seen, and to fill a new size
LOOK_AGAIN = 5.0               # seconds before a folder is looked at again when the window comes to the front


# --- background work -----------------------------------------------------------------------
class Worker(QtCore.QThread):
    """Runs fn(progress, cancelled) off the UI thread."""

    progress = QtCore.Signal(float)
    finished_ok = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    def __init__(self, fn) -> None:
        super().__init__()
        self._fn = fn
        self.cancel_requested = False

    def run(self) -> None:
        try:
            fn, self._fn = self._fn, None                # it holds a whole song: let go when done
            result = fn(self.progress.emit, lambda: self.cancel_requested)
        except SongError as exc:
            print(exc, file=sys.stderr)
            self.failed.emit(str(exc))
        except MemoryError:
            self.failed.emit("There isn't enough memory for this song.")
        except Exception:  # noqa: BLE001 - details go to the log, not on screen
            traceback.print_exc()
            self.failed.emit("Something went wrong. The details are in the log folder (see About).")
        else:
            self.finished_ok.emit(result)


_running: set[Worker] = set()        # a QThread must not be garbage-collected while it runs


def run_worker(fn, done, failed=None, progress=None) -> Worker:
    w = Worker(fn)
    w.finished_ok.connect(done)
    if failed is not None:
        w.failed.connect(failed)
    if progress is not None:
        w.progress.connect(progress)
    _running.add(w)

    def over() -> None:
        _running.discard(w)
        w.deleteLater()                  # also undoes its connections, which would keep it alive

    w.finished.connect(over)
    w.start()
    return w


def fmt_time(seconds: float) -> str:
    s = int(max(0, seconds))
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def say(parent, title: str, text: str, icon=QtWidgets.QMessageBox.Icon.Warning) -> None:
    """A message with file names in it: shown as plain text, never as HTML."""
    box = QtWidgets.QMessageBox(icon, title, "", QtWidgets.QMessageBox.StandardButton.Ok, parent)
    box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
    box.setText(text)
    title_bar_dark(box, not C["light"])
    run(box)


# --- song list -----------------------------------------------------------------------------
META_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1


class SongDelegate(QtWidgets.QStyledItemDelegate):
    """Title on top, artist · length underneath in a quieter colour."""

    def paint(self, painter, option, index) -> None:
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        title, meta = opt.text, index.data(META_ROLE) or ""
        opt.text = ""
        opt.widget.style().drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        r = opt.rect.adjusted(12, 8, -12, -8)
        painter.save()
        f = QtGui.QFont(opt.font)
        painter.setFont(f)
        painter.setPen(QtGui.QColor(C["text"]))
        fm = QtGui.QFontMetrics(f)
        painter.drawText(r, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignTop,
                         fm.elidedText(title, QtCore.Qt.TextElideMode.ElideRight, r.width()))
        if f.pixelSize() > 0:                     # stylesheet sizes are in px
            f.setPixelSize(round(f.pixelSize() * 0.88))
        else:
            f.setPointSizeF(f.pointSizeF() * 0.88)
        painter.setFont(f)
        painter.setPen(QtGui.QColor(C["muted"]))
        painter.drawText(r, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignBottom,
                         QtGui.QFontMetrics(f).elidedText(meta, QtCore.Qt.TextElideMode.ElideRight, r.width()))
        painter.restore()

    def sizeHint(self, option, index):
        return QtCore.QSize(200, QtGui.QFontMetrics(option.font).height() * 2 + 22)


class LibraryDialog(QtWidgets.QDialog):
    """Pick a song from Music, Downloads and the save folder's surroundings, or browse."""

    _cache: list[Song] | None = None

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Choose a song")
        self.resize(520, 600)
        self.chosen: str | None = None             # a song file, or a folder to play

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText("Search your music")
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)

        self.list = QtWidgets.QListWidget()
        self.list.setItemDelegate(SongDelegate(self.list))
        self.list.itemActivated.connect(self._accept_item)
        self.list.itemDoubleClicked.connect(self._accept_item)
        self.message = plain("Looking for music…", "muted")
        self.message.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.stack = QtWidgets.QStackedWidget()
        self.stack.addWidget(self.message)
        self.stack.addWidget(self.list)
        lay.addWidget(self.stack, 1)

        row = QtWidgets.QHBoxLayout()
        browse = QtWidgets.QPushButton("Browse files…")
        browse.clicked.connect(self._browse)
        row.addWidget(browse)
        folder = QtWidgets.QPushButton("Open folder…")
        folder.setToolTip("Play every song in a folder, one after another (Ctrl+Shift+O)")
        folder.clicked.connect(self._browse_folder)
        row.addWidget(folder)
        row.addStretch(1)
        cancel = QtWidgets.QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        lay.addLayout(row)

        self._dirs = dirs = search_dirs(save_dir())
        if LibraryDialog._cache is not None:
            self._show(LibraryDialog._cache)

        def scan(_progress, _cancelled) -> list[Song]:
            LibraryDialog._cache = songs = scan_library(dirs)          # also when this is closed by then
            return songs
        self._worker = run_worker(scan, self._show)

    def _show(self, songs: list[Song]) -> None:
        current = self.list.currentItem().data(QtCore.Qt.ItemDataRole.UserRole) if self.list.currentItem() else None
        self.list.clear()
        if not songs:
            where = ", ".join(pretty_dir(d) for d in self._dirs)
            self.message.setText(f"No songs found in {where}.\nUse “Browse files…” to pick one anywhere.")
            self.stack.setCurrentWidget(self.message)
            return
        for s in songs:
            meta = " · ".join(x for x in (s.artist, fmt_time(s.seconds) if s.seconds else None) if x)
            item = QtWidgets.QListWidgetItem(s.title)
            item.setData(QtCore.Qt.ItemDataRole.UserRole, s.path)
            item.setData(META_ROLE, meta)
            tip(item, s.path)
            self.list.addItem(item)
            if s.path == current:
                self.list.setCurrentItem(item)
        self.search.setPlaceholderText(f"Search {len(songs)} songs")
        self.stack.setCurrentWidget(self.list)
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        q = text.casefold().strip()
        for i in range(self.list.count()):
            it = self.list.item(i)
            hay = f"{it.text()} {it.data(META_ROLE) or ''}".casefold()
            it.setHidden(bool(q) and q not in hay)

    def _accept_item(self, item: QtWidgets.QListWidgetItem) -> None:
        self.chosen = item.data(QtCore.Qt.ItemDataRole.UserRole)
        self.accept()

    def _browse(self) -> None:
        exts = " ".join(f"*{e}" for e in sorted(AUDIO_EXTS))
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open a song", str(self._dirs[0]), f"Audio ({exts});;All files (*)"
        )
        if path:
            self.chosen = path
            self.accept()

    def _browse_folder(self) -> None:
        folder = ask_folder(self)
        if folder:
            self.chosen = folder
            self.accept()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        # Typing anywhere searches; arrows move through the list.
        if e.key() in (QtCore.Qt.Key.Key_Down, QtCore.Qt.Key.Key_Up) and self.search.hasFocus():
            self.list.setFocus()
            self.list.keyPressEvent(e)
            return
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            item = self.list.currentItem() or next(
                (self.list.item(i) for i in range(self.list.count()) if not self.list.item(i).isHidden()), None
            )
            if item is not None and not item.isHidden():
                self._accept_item(item)
                return
        super().keyPressEvent(e)


def ask_folder(parent) -> str:
    start = last_folder() or str(search_dirs()[0])
    return QtWidgets.QFileDialog.getExistingDirectory(parent, "Play a folder", start)


class TrackDelegate(QtWidgets.QStyledItemDelegate):
    """A sidebar row: track number and song name, lit when it is the one playing."""

    def paint(self, painter, option, index) -> None:
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        title, playing = opt.text, bool(index.data(PLAYING_ROLE))
        loved, gone = bool(index.data(LOVED_ROLE)), bool(index.data(GONE_ROLE))
        hover = bool(opt.state & QtWidgets.QStyle.StateFlag.State_MouseOver)
        opt.text = ""
        opt.widget.style().drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        r = opt.rect.adjusted(14, 0, -10, 0)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        f = QtGui.QFont(opt.font)
        f.setWeight(QtGui.QFont.Weight.Bold if playing else QtGui.QFont.Weight.DemiBold)
        if playing:                                  # lit glass, with a bar of light on its left edge
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(C["playing_bg"]))
            painter.drawRoundedRect(QtCore.QRectF(opt.rect).adjusted(0, 1, 0, -1), 10, 10)
            painter.setBrush(QtGui.QColor(C["accent"]))
            painter.drawRoundedRect(QtCore.QRectF(opt.rect.left(), r.center().y() - 8, 3, 17), 1.5, 1.5)
        elif opt.state & QtWidgets.QStyle.StateFlag.State_Selected and opt.widget.hasFocus():
            painter.setPen(QtGui.QPen(QtGui.QColor(C["line"]), 1))   # where the arrow keys are
            painter.drawRoundedRect(QtCore.QRectF(opt.rect).adjusted(1, 1, -1, -1), 10, 10)
        painter.setFont(f)
        painter.setPen(QtGui.QColor(C["accent"] if playing else C["muted"]))
        painter.drawText(QtCore.QRect(r.left(), r.top(), 24, r.height()),
                         QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                         str(index.row() + 1))
        if loved or hover:                           # hovering shows where to press
            side = 15
            draw_icon(painter, "heart", C["accent"] if loved else C["muted"],
                      QtCore.QRectF(opt.rect.right() - 10 - side, r.center().y() - side / 2, side, side), full=loved)
            r.adjust(0, 0, -side - 8, 0)
        painter.setPen(QtGui.QColor(C["text"]))
        if gone:
            painter.setOpacity(0.4)
        tr = r.adjusted(28, 0, 0, 0)
        painter.drawText(tr, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                         QtGui.QFontMetrics(f).elidedText(title, QtCore.Qt.TextElideMode.ElideRight, tr.width()))
        painter.restore()

    def sizeHint(self, option, index):
        return QtCore.QSize(180, QtGui.QFontMetrics(option.font).height() + 20)


PLAYING_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2
LOVED_ROLE = QtCore.Qt.ItemDataRole.UserRole + 3      # one of the favourites
GONE_ROLE = QtCore.Qt.ItemDataRole.UserRole + 4       # the file isn't there now


# --- main window ---------------------------------------------------------------------------
class MainWindow(GlassWindow, QtWidgets.QMainWindow):
    quitting = QtCore.Signal()

    def __init__(self, open_path: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Sloreba")
        self.theme = themes.find(settings.get("look/colours"))
        self.setStyleSheet(set_theme(self.theme, self._is_light()))
        self.setAcceptDrops(True)
        self.set_up_glass()
        self.setMinimumWidth(600)
        self._fit_to_screen()
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)     # so Space plays before anything is clicked

        self.player = Player()
        # The sound carries on from song to song and from one run to the next: whatever you last
        # set is what the next song plays with.
        self.params = last_sound()
        self._remember = QtCore.QTimer(self, singleShot=True, interval=400)
        self._remember.timeout.connect(lambda: set_last_sound(self.params))
        self._remember_volume = QtCore.QTimer(self, singleShot=True, interval=400)
        self._remember_volume.timeout.connect(self._store_volume)
        # Playing a folder: the songs in order, which one is playing, and the next one decoded
        # ahead of time so it starts without a gap.
        self._queue: list[str] = []
        self._queue_folder = ""                      # "" while there are songs: the favourites
        self._whole = True                           # with the folders in it (see Place)
        self._missing: frozenset[str] = frozenset()  # songs in the queue whose files aren't there now
        self.places, self.favourites = places.Places(), places.Favourites()
        self._going: Place | None = None             # its songs are being looked up
        self._waiting: Place | None = None           # wasn't there at the start: tried again later
        self._looking = False                        # is the folder being looked at again?
        self._looked = self._kept = time.monotonic()
        self._numbered = False                       # most file names in it start with a track number
        self._index = -1
        self._order: list[int] = []                  # shuffled play order; empty when shuffle is off
        self._target: tuple[str, int] | None = None  # the song wanted now (see _play_at), while decoding
        self._decoding: str | None = None            # the song being decoded, wanted or prepared
        self._prefetched: tuple | None = None
        self._art: art.Art | None = None             # the song's cover, or a picture from the owner's folder
        self._art_since = 0.0                        # seconds it has been seen while playing
        self._art_looking = False
        self._layer: tuple | None = None             # (what for, the picture with the ring's window in it)
        self._words: lyrics.Lyrics | None = None
        self._words_mine = False                     # given by the owner: these can be taken away
        self._words_turn = 0
        self._sleep: float | str = 0.0               # when the music stops, "song": after this one, 0: it doesn't
        self._ticked = time.monotonic()              # the last look at the player
        self._sleeping = QtCore.QTimer(self, interval=150)      # turning the sound down
        self._sleeping.timeout.connect(self._softer)
        self._quieter = 1.0
        self._skipped = 0                            # unreadable songs in a row
        self._interrupted = False                    # a song was playing when the wanted one was chosen
        self._start_at = 0.0                         # seconds into the wanted song
        self._start_when_ready = True                # or was pause pressed while it is being opened
        self._path = ""
        self._listed: tuple | None = None
        self._audio: np.ndarray | None = None
        self._sr = 44100
        self._title = self._shown = ""               # as saved, and as shown (without a track number)
        self._artist: str | None = None
        self._exporter: Worker | None = None
        self._quit_after_save = False
        self._closing = False
        self._tucked = False                         # minimised, by ourselves
        self.updates = Updates(self.saving, self)
        self._session_end = float("-inf")            # when the computer last asked to shut down

        self._build()
        self._sync_controls()
        self._set_song_state("empty")

        self.sound_menu = self._build_sound_menu()
        self.mini = MiniPlayer(self.sound_menu)
        self.mini.setStyleSheet(current_style())
        self.mini.play_pause.connect(self._toggle_play)
        self.mini.next.connect(self._next)
        self.mini.previous.connect(self._previous)
        self.mini.seek.connect(self._seek)
        self.mini.expand.connect(self.bring_forward)
        self.tray: Tray | None = None
        if Tray.available():
            self.tray = Tray(QtWidgets.QApplication.windowIcon(), self.sound_menu, self)
            self.tray.menu.setStyleSheet(current_style())
            for signal, fn in (
                (self.tray.show_window, self.bring_forward), (self.tray.toggle_window, self._toggle_window),
                (self.tray.play_pause, self._toggle_play), (self.tray.next, self._next),
                (self.tray.previous, self._previous), (self.tray.show_mini, self._show_mini),
                (self.tray.about, self._about), (self.tray.quit, self.quit),
            ):
                signal.connect(fn)
        self.media_keys = MediaKeys({"play_pause": self._toggle_play, "next": self._next,
                                     "previous": self._previous, "stop": self._stop})
        self.media_controls = MediaControls({
            "play_pause": self._toggle_play, "next": self._next, "previous": self._previous, "stop": self._stop,
            "raise": self.bring_forward, "quit": self.quit, "move": self._nudge, "open": self._open,
            "go_to": lambda s: self._nudge(s - self._heard_seconds()),
            "volume": lambda v: self.volume_btn.set_volume(min(max(v, 0.0), 1.0)),
            "shuffle": lambda on: on != settings.get("play/shuffle") and self._toggle_shuffle(),
            "loop": self._set_loop}, self._heard_seconds, self)
        QtGui.QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_changed)
        clean_leftovers(save_dir())

        self._ticker = QtCore.QTimer(self)
        self._ticker.setInterval(33)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()
        self._film = QtCore.QTimer(self, interval=50)                # a theme's moving background
        self._film.timeout.connect(self._move_scene)
        self._lively = False                         # is there music? Without it the background rests
        self._film_woken = 0.0
        self._moved = self._calm_looked = 0.0
        self._calm = False

        # Keys without Ctrl are in keyPressEvent: there, the control that has focus goes first.
        for keys, fn in (
            ("Ctrl+O", self._choose_song),
            ("Ctrl+Shift+O", self._choose_folder),
            ("Ctrl+S", self._save),
            ("Ctrl+M", self._show_mini),
            ("Ctrl+L", self._lyrics_pressed),
            ("Ctrl+F", self._search),
            ("Ctrl+Q", self.quit),
            ("Ctrl+,", self._settings),
            ("F1", self._about),
        ):
            QtGui.QShortcut(QtGui.QKeySequence(keys), self, fn)

        if open_path:
            QtCore.QTimer.singleShot(0, lambda: self._open(open_path))

    # --- layout ----------------------------------------------------------------------------
    def _fit_to_screen(self) -> None:
        w, h = settings.pair("window/size") or (1000, 800)
        screen = QtGui.QGuiApplication.primaryScreen()
        if screen is not None:
            room = screen.availableGeometry()
            w, h = min(w, room.width() - 20), min(h, room.height() - 50)
        self.resize(max(w, 600), max(h, 400))
        if screen is not None:                       # Qt would only do this for the size it had when it was made
            self.move(room.x() + max(0, room.width() - self.width()) // 2,
                      room.y() + max(0, room.height() - self.height()) // 2)

    def _build(self) -> None:
        def column(widget, side: int = 20) -> QtWidgets.QHBoxLayout:
            """In the middle, and never wider than COLUMN."""
            row = QtWidgets.QHBoxLayout()
            row.setContentsMargins(side, 0, side, 0)
            row.addStretch(1)
            row.addWidget(widget, 1000)
            row.addStretch(1)
            widget.setMaximumWidth(COLUMN)
            return row

        central = QtWidgets.QWidget(objectName="page")
        split = QtWidgets.QHBoxLayout(central)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)
        split.addWidget(self._build_sidebar())
        stage = QtWidgets.QVBoxLayout()
        stage.setSpacing(0)
        split.addLayout(stage, 1)
        self.setCentralWidget(central)
        stage.addWidget(self._build_strip())

        scroll = QtWidgets.QScrollArea()
        scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QtWidgets.QWidget(objectName="page")
        scroll.setWidget(page)
        scroll.viewport().setAutoFillBackground(False)
        stage.addWidget(scroll, 1)
        self.update_card = UpdateCard(self.updates, central)
        self.updates.wanted.connect(self._show_news)
        stage.addWidget(self.update_card)
        scroll.verticalScrollBar().valueChanged.connect(lambda _v: self.update())      # the picture goes with the ring
        root = QtWidgets.QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 6)
        root.setSpacing(10)

        # The song
        card = self.card = Panel("bare")
        cl = QtWidgets.QVBoxLayout(card)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        self.song_stack = QtWidgets.QStackedWidget()
        cl.addWidget(self.song_stack)

        # - empty state
        empty = QtWidgets.QWidget()
        el = QtWidgets.QVBoxLayout(empty)
        el.setContentsMargins(0, 18, 0, STRIP)          # in the middle of the window, not of what is under the strip
        el.setSpacing(8)
        el.addStretch(1)
        el.addWidget(SnailPicture(), 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        el.addSpacing(18)
        t = set_role(QtWidgets.QLabel("Pick a song to slow down"), "role", "title")
        t.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        hint = set_role(QtWidgets.QLabel("Or drop a song or a folder anywhere here."), "role", "muted")
        hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_error = plain(role="error")
        self.empty_error.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_error.setWordWrap(True)
        self.empty_error.hide()
        choose = set_role(QtWidgets.QPushButton("Choose a song"), "kind", "primary")
        choose.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        choose.clicked.connect(self._choose_song)
        el.addWidget(t)
        el.addWidget(hint)
        el.addSpacing(14)
        el.addWidget(choose, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        play_folder = set_role(QtWidgets.QPushButton("Play a whole folder"), "kind", "link")
        play_folder.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        play_folder.clicked.connect(lambda: self._show_places(play_folder))
        el.addWidget(play_folder, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        el.addWidget(self.empty_error)
        el.addStretch(1)
        self.song_stack.addWidget(empty)

        # - loaded state
        loaded = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(loaded)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        self.ring = Ring()
        self.ring.seek.connect(self._seek)
        self.ring.moved.connect(self.update)
        ll.addWidget(self.ring, 1)
        self.words = LyricsView()
        self.words.seek.connect(self._go_to_line)
        self.words.hide()
        ll.addWidget(self.words, 1)
        ll.addSpacing(10)
        self.title_label = plain(role="title")
        self.title_label.setWordWrap(True)
        self.title_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.title_label.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Minimum)
        ll.addWidget(self.title_label)
        self.subtitle = ElidedLabel("muted", align=QtCore.Qt.AlignmentFlag.AlignHCenter)
        ll.addWidget(self.subtitle)
        times = QtWidgets.QHBoxLayout()
        times.setSpacing(5)
        self.pos_label = QtWidgets.QLabel("0:00")
        self.dur_label = set_role(QtWidgets.QLabel("0:00"), "role", "muted")
        times.addStretch(1)
        times.addWidget(self.pos_label)
        times.addWidget(set_role(QtWidgets.QLabel("/"), "role", "muted"))
        times.addWidget(self.dur_label)
        times.addStretch(1)
        ll.addLayout(times)
        ll.addSpacing(4)
        self.wave = Waveform()                       # only to place effects by
        self.wave.setFixedHeight(44)
        self.wave.seek.connect(self._seek)
        self.wave.hide()
        ll.addWidget(self.wave)
        self.lane = MomentLane()
        self.lane.colors = {k: e.color for k, e in EFFECTS.items()}
        self.lane.labels = {k: e.label for k, e in EFFECTS.items()}
        self.lane.changed.connect(self._set_moments)
        self.lane.selected.connect(self._select_moment)
        ll.addWidget(self.lane)
        transport = QtWidgets.QGridLayout()
        transport.setColumnStretch(0, 1)
        transport.setColumnStretch(2, 1)
        self.add_btn = set_role(QtWidgets.QPushButton("+ Add effect"), "kind", "chip")
        self.add_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.add_btn.setToolTip("Put an effect on the song from where it's playing now")
        add_menu = soft_menu(QtWidgets.QMenu(self.add_btn))
        for key, eff in EFFECTS.items():
            add_menu.addAction(eff.label, lambda k=key: self._add_moment(k))
        self.add_btn.setMenu(add_menu)
        self.add_btn.setStyleSheet("QPushButton::menu-indicator { width: 0; }")
        transport.addWidget(self.add_btn, 0, 0, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.play_btn = PlayButton(size=70)
        self.play_btn.clicked.connect(self._toggle_play)
        center = QtWidgets.QHBoxLayout()
        center.setSpacing(8)
        self.shuffle_btn = IconButton("shuffle", "Shuffle")
        self.shuffle_btn.clicked.connect(self._toggle_shuffle)
        self.repeat_btn = IconButton("repeat", "Repeat")
        self.repeat_btn.clicked.connect(self._cycle_repeat)
        center.addWidget(self.shuffle_btn)
        self.prev_btn = SkipButton(forward=False)
        self.prev_btn.clicked.connect(self._previous)
        self.next_btn = SkipButton(forward=True)
        self.next_btn.clicked.connect(self._next)
        center.addWidget(self.prev_btn)
        center.addWidget(self.play_btn)
        center.addWidget(self.next_btn)
        center.addWidget(self.repeat_btn)
        transport.addLayout(center, 0, 1)
        aside = QtWidgets.QHBoxLayout()
        aside.setSpacing(2)
        self.lyrics_btn = IconButton("lyrics", "Add lyrics (Ctrl+L)")
        self.lyrics_btn.clicked.connect(self._lyrics_pressed)
        aside.addWidget(self.lyrics_btn)
        self.heart_btn = IconButton("heart", "Add to favourites (F)", fills=True)
        self.heart_btn.clicked.connect(lambda: self._toggle_favourite(self._path))
        aside.addWidget(self.heart_btn)
        self.volume_btn = VolumeButton()
        self.volume_btn.set_volume(settings.get("play/volume"))
        self.player.set_volume(settings.get("play/volume"))
        self.volume_btn.changed.connect(self._set_volume)
        aside.addWidget(self.volume_btn)
        self.more_song_btn = IconButton("more", "More")
        self.more_song_btn.clicked.connect(self._show_song_menu)
        aside.addWidget(self.more_song_btn)
        for side in (0, 2):                          # so play is in the middle whatever is beside it
            transport.setColumnMinimumWidth(side, aside.sizeHint().width())
        transport.addLayout(aside, 0, 2, QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter)
        ll.addLayout(transport)
        self.notice = plain(role="error")
        self.notice.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.notice.setWordWrap(True)
        self.notice.hide()
        ll.addWidget(self.notice)
        ll.addWidget(self._build_moment_editor())
        self.song_stack.addWidget(loaded)

        # - loading state
        loading = QtWidgets.QWidget()
        ld = QtWidgets.QVBoxLayout(loading)
        ld.setContentsMargins(0, 40, 0, 40)
        self.loading_label = ElidedLabel("muted", QtCore.Qt.TextElideMode.ElideMiddle, QtCore.Qt.AlignmentFlag.AlignHCenter)
        ld.addWidget(self.loading_label)
        self.song_stack.addWidget(loading)
        self._pages = {"empty": empty, "loaded": loaded, "loading": loading}

        root.addLayout(column(card), 1)

        # Sound (once a song is loaded)
        self.controls = Panel("bare")
        ctl = QtWidgets.QVBoxLayout(self.controls)
        ctl.setContentsMargins(0, 6, 0, 0)
        ctl.setSpacing(4)
        chips = QtWidgets.QWidget()
        flow = self._chips = FlowLayout(chips, middle=True)
        self.preset_buttons: dict[str, QtWidgets.QPushButton] = {}
        for name in ["Original", *PRESETS]:
            b = set_role(QtWidgets.QPushButton(name), "kind", "chip")
            b.setCheckable(True)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=name: self._apply_preset(n))
            flow.addWidget(b)
            self.preset_buttons[name] = b
        self.keep_sound_btn = set_role(QtWidgets.QPushButton("Save this sound"), "kind", "link")
        self.keep_sound_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.keep_sound_btn.setToolTip("Keep how it sounds now under a name of your own")
        self.keep_sound_btn.clicked.connect(self._keep_sound)
        self._my_sounds: dict[str, Params] = {}
        self._fill_sounds()
        ctl.addWidget(chips)
        ctl.addSpacing(8)

        self.speed = SliderRow("Speed", 0.5, 2.0, 0.01, lambda v: f"{v:.2f}×", rest=1.0)
        self.speed.changed.connect(lambda v: self._set(speed=round(v, 2)))
        self.reverb = SliderRow("Reverb", 0.0, 1.0, 0.01, lambda v: f"{v * 100:.0f}%")
        self.reverb.changed.connect(lambda v: self._set(reverb=round(v, 2)))
        self.bass = SliderRow("Bass", 0.0, 1.0, 0.01, lambda v: f"+{v * 15:.1f} dB" if v else "Off")
        self.bass.changed.connect(lambda v: self._set(bass=round(v, 2)))
        for row in (self.speed, self.reverb, self.bass):
            ctl.addWidget(row)

        # More (on tap)
        self.more_btn = MoreButton("Pitch and more effects")
        self.more_btn.toggled.connect(self._toggle_more)
        below = QtWidgets.QHBoxLayout()
        below.setSpacing(26)
        below.addStretch(1)
        below.addWidget(self.more_btn)
        below.addWidget(self.keep_sound_btn)
        below.addStretch(1)
        ctl.addLayout(below)

        self.more = QtWidgets.QWidget()
        ml = QtWidgets.QVBoxLayout(self.more)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(10)
        self.keep_pitch = Toggle("Keep original pitch")
        self.keep_pitch.toggled.connect(lambda on: self._set(keep_pitch=on))
        ml.addWidget(self.keep_pitch)
        kp_hint = set_role(QtWidgets.QLabel(
            "Turn off for a vinyl-style slowdown: deeper and smoother, like a record played slow."
        ), "role", "muted")
        kp_hint.setWordWrap(True)
        kp_hint.setContentsMargins(50, 0, 0, 4)
        ml.addWidget(kp_hint)
        self.pitch = SliderRow("Pitch", -12, 12, 1, lambda v: f"{v:+.0f} st" if v else "0", rest=0, middle=True)
        self.pitch.changed.connect(lambda v: self._set(pitch=float(v)))
        ml.addWidget(self.pitch)
        ml.addWidget(set_role(QtWidgets.QLabel("On the whole song"), "role", "muted"))
        fx = QtWidgets.QWidget()
        fl = FlowLayout(fx)
        self.fx_buttons: dict[str, QtWidgets.QPushButton] = {}
        for key, label in (("underwater", "Underwater"), ("telephone", "Telephone"), ("eightd", "8D Audio")):
            b = set_role(QtWidgets.QPushButton(label), "kind", "chip")
            b.setCheckable(True)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.toggled.connect(lambda on, k=key: self._set(**{k: on}))
            fl.addWidget(b)
            self.fx_buttons[key] = b
        ml.addWidget(fx)
        self.more.hide()
        ctl.addWidget(self.more)

        root.addLayout(column(self.controls))

        # Save: at the bottom, always in reach
        self.dock = Panel("bare")
        self.dock.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Fixed)
        dock = QtWidgets.QVBoxLayout(self.dock)
        dock.setContentsMargins(0, 0, 0, 0)
        self.save_stack = QtWidgets.QStackedWidget()
        dock.addWidget(self.save_stack)
        idle = QtWidgets.QWidget()
        self.save_btn = set_role(QtWidgets.QPushButton("Save song"), "kind", "primary")
        self.save_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._save)
        where = QtWidgets.QHBoxLayout(idle)
        where.setContentsMargins(0, 0, 0, 0)
        where.setSpacing(12)
        self.where_label = ElidedLabel("muted", QtCore.Qt.TextElideMode.ElideMiddle)
        where.addWidget(self.where_label, 0)
        change_dir = set_role(QtWidgets.QPushButton("Change"), "kind", "link")
        change_dir.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        change_dir.setToolTip("Save songs to another folder")
        change_dir.clicked.connect(self._choose_save_dir)
        where.addWidget(change_dir)
        where.addStretch(1)
        where.addWidget(self.save_btn)
        self.save_stack.addWidget(idle)
        self._show_save_dir()

        running = QtWidgets.QWidget()
        rl = QtWidgets.QHBoxLayout(running)
        rl.setContentsMargins(0, 0, 12, 0)
        rl.setSpacing(16)
        self.save_label = ElidedLabel("", QtCore.Qt.TextElideMode.ElideMiddle)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        cancel = self.cancel_btn = set_role(QtWidgets.QPushButton("Cancel"), "kind", "link")
        cancel.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self._cancel_save)
        rl.addWidget(self.save_label, 3)
        rl.addWidget(self.progress, 2)
        rl.addWidget(cancel)
        self.save_stack.addWidget(running)

        done = QtWidgets.QWidget()
        dl = QtWidgets.QHBoxLayout(done)
        dl.setContentsMargins(0, 0, 12, 0)
        dl.setSpacing(16)
        self.done_label = ElidedLabel("", QtCore.Qt.TextElideMode.ElideMiddle)
        dl.addWidget(self.done_label, 1)
        for text, fn in (("Show in folder", self._show_saved), ("Save again", self._save)):
            b = set_role(QtWidgets.QPushButton(text), "kind", "link")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            dl.addWidget(b)
        self.save_stack.addWidget(done)
        self._saved_path: Path | None = None
        stage.addLayout(column(self.dock))
        stage.addSpacing(16)
        for b in self.findChildren(QtWidgets.QAbstractButton):       # clicking must not steal Space
            if b.focusPolicy() != QtCore.Qt.FocusPolicy.NoFocus:
                b.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self._sync_modes()

    def _build_sidebar(self) -> QtWidgets.QWidget:
        """The album you're in: every song, the one playing marked. Click one to play it."""
        self.sidebar = SidePanel()
        self.sidebar.setFixedWidth(252)
        lay = QtWidgets.QVBoxLayout(self.sidebar)
        lay.setContentsMargins(12, 22, 8, 12)
        lay.setSpacing(2)
        self.album_label = ElidedLabel("album")
        self.album_label.setContentsMargins(10, 0, 0, 0)
        self.count_label = set_role(QtWidgets.QLabel(), "role", "muted")
        self.count_label.setContentsMargins(10, 0, 0, 0)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(4)
        head.addWidget(self.album_label, 1)
        self.places_btn = IconButton("down", "Folders and favourites", 28)
        self.places_btn.clicked.connect(lambda: self._show_places(self.places_btn))
        self.search_btn = IconButton("search", "Search these songs (Ctrl+F)", 28)
        self.search_btn.clicked.connect(self._search)
        head.addWidget(self.search_btn)
        head.addWidget(self.places_btn)
        lay.addLayout(head)
        lay.addWidget(self.count_label)
        lay.addSpacing(12)
        self.search_box = QtWidgets.QLineEdit()
        self.search_box.setPlaceholderText("Search")
        self.search_box.setClearButtonEnabled(True)
        self.search_box.textChanged.connect(self._filter_tracks)
        self.search_box.hide()
        lay.addWidget(self.search_box)
        lay.addSpacing(4)
        self.tracks = TrackList(objectName="tracks")
        self.tracks.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.tracks.setAccessibleName("Songs in this album")
        self.tracks.setItemDelegate(TrackDelegate(self.tracks))
        self.tracks.setMouseTracking(True)
        self.tracks.heart.connect(lambda row: self._toggle_favourite(self._queue[row]))
        self.tracks.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tracks.itemClicked.connect(lambda item: self._pick_track(self.tracks.row(item)))
        self.tracks.itemActivated.connect(lambda item: self._pick_track(self.tracks.row(item)))
        self.tracks.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tracks.customContextMenuRequested.connect(self._track_menu)
        lay.addWidget(self.tracks, 1)
        self.sidebar.hide()
        return self.sidebar

    def _build_strip(self) -> QtWidgets.QWidget:
        """The top edge: a few quiet things to do on the left, the window's buttons on the right."""
        strip = QtWidgets.QWidget()
        strip.setFixedHeight(STRIP)
        lay = QtWidgets.QHBoxLayout(strip)
        lay.setContentsMargins(24, 0, 0, 0)
        lay.setSpacing(4)
        self.song_btn = IconButton("song", "Choose a song (Ctrl+O)", 32)
        self.song_btn.clicked.connect(self._choose_song)
        self.mini_btn = IconButton("float", "Floating player (Ctrl+M)", 32)
        self.mini_btn.clicked.connect(self._show_mini)
        self.folder_btn = IconButton("folder", "Folders, playlists and favourites", 32)
        self.folder_btn.clicked.connect(lambda: self._show_places(self.folder_btn))
        self.theme_btn = IconButton("sun", "Light mode", 32)
        self.theme_btn.clicked.connect(self._toggle_theme)
        self.settings_btn = IconButton("settings", "Settings and themes (Ctrl+,)", 32)
        self.settings_btn.clicked.connect(self._settings)
        for b in (self.song_btn, self.folder_btn, self.theme_btn, self.settings_btn, self.mini_btn):
            lay.addWidget(b)
        lay.addStretch(1)
        self.buttons = WindowButtons(self)
        lay.addWidget(self.buttons, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        self._label_theme_button()
        return strip

    def paintEvent(self, event) -> None:  # noqa: N802
        self.paint_glass(event)

    def cards(self) -> list[QtCore.QRect]:
        """The sidebar and the cards are frosted glass: nothing moves behind them."""
        return [QtCore.QRect(w.mapTo(self, QtCore.QPoint(0, 0)), w.size())
                for w in (self.sidebar, self.card, self.controls, self.dock, self.update_card.card, self.title_label, self.words) if w.isVisible()]

    def _move_scene(self) -> None:
        """The next picture of the moving background."""
        now = time.monotonic()
        if now - self._calm_looked > 5:
            self._calm_looked, self._calm = now, scenes.calm()
        if not C["scene"] or not self.isVisible() or self.isMinimized():
            self._film.stop()                        # it starts again with the window or the theme
            return
        if not self._lively and now - self._film_woken > SETTLE:
            self._film.stop()                        # it starts again with the music
            return
        if self._calm:
            self._film.setInterval(3000)
            return
        self._film.setInterval(scenes.FRAME[C["scene"]] * (1 if self.isActiveWindow() else 2))
        dt, self._moved = min(now - self._moved, 0.2), now
        if self._scene is None or self._scene.key != C["key"]:
            self._scene = scenes.Scene(C["scene"], C)
        region = self._scene.move(dt, self.width(), self.height(), self.cards())
        if not region.isEmpty():
            self.update(region)

    def _wake_scene(self) -> None:
        self._film_woken = time.monotonic()
        if not C["scene"]:
            self._scene = None
        elif not self._film.isActive():
            self._film.start()

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.WindowStateChange:
            self._wake_scene()
        if event.type() == QtCore.QEvent.Type.WindowStateChange and self.buttons is not None:
            self.buttons.sync()
            self.place_grips()
        elif event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow():
            self._tucked = False
            self._check_files()
            if LINUX and self._look_again is not None:
                self._look_again.start()                  # perhaps another wallpaper: Windows says so by itself

    def _pick_track(self, row: int) -> None:
        if not 0 <= row < len(self._queue):
            return
        if row != self._index or self._queue[row] != self._path:
            self._index = row
            self._reshuffle()                         # from here on, every other song once
            self._play_at(row)
        elif not self.player.is_playing and self._target is None:
            self._toggle_play()

    # --- themes, light / dark ----------------------------------------------------------------
    def _is_light(self) -> bool:
        """The saved choice, or the computer's own light/dark setting until one is made."""
        name = theme_name()
        if name in ("light", "dark"):
            return name == "light"
        return QtGui.QGuiApplication.styleHints().colorScheme() == QtCore.Qt.ColorScheme.Light

    def _toggle_theme(self) -> None:
        self._set_mode("dark" if self._is_light() else "light")

    def _set_mode(self, name: str) -> None:
        """"light", "dark", or "" for the computer's own setting."""
        set_theme_name(name)
        self._apply_theme()

    def _keep_theme(self, theme: Theme) -> None:
        settings.put("look/colours", theme.id)
        self.theme = theme
        self._apply_theme()

    def _apply_theme(self, trying: Theme | None = None) -> None:
        self.setStyleSheet(set_theme(trying or self.theme, self._is_light()))
        self.mini.setStyleSheet(current_style())
        if self.tray is not None:
            self.tray.menu.setStyleSheet(current_style())
        self.dress(not C["light"])
        self.mini.dress(not C["light"])
        self._label_theme_button()
        self._wake_scene()
        for top in (self, self.mini):
            for w in top.findChildren(QtWidgets.QWidget):
                w.update()                            # hand-drawn parts read the new colours

    def _system_changed(self) -> None:
        """The computer went from light to dark or back."""
        if theme_name():
            return
        self._apply_theme()
        for dialog in self.findChildren(QtWidgets.QDialog):
            if isinstance(dialog, (AboutDialog, LibraryDialog)):       # the settings see to themselves
                self._dress_dialog(dialog)

    @staticmethod
    def _dress_dialog(dialog: QtWidgets.QDialog) -> None:
        dialog.setStyleSheet(current_style())
        title_bar_dark(dialog, not C["light"])

    def _label_theme_button(self) -> None:
        light = self._is_light()
        self.theme_btn.set_state("moon" if light else "sun", "Dark mode" if light else "Light mode")

    def _settings(self) -> None:
        run(SettingsDialog(self if self.isVisible() else None, lambda: self.theme, self._apply_theme, self._keep_theme,
                           self._set_mode, self._about, self.tray.stay.setChecked if self.tray is not None else None,
                           self.updates, self._pictures_changed))

    def _show_news(self, new: bool) -> None:
        dialog = UpdateDialog(self if self.isVisible() else None, self.updates, new)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.open()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.dress(not C["light"])
        self._wake_scene()

    # --- the picture behind it all -----------------------------------------------------------
    def layer(self, dpr: float) -> tuple[tuple, QtGui.QPixmap] | None:
        """The cover, or the snail, with the ring's window in it. Made once for a song and size."""
        if self._audio is None or not self.isVisible():
            return None
        if self.reading:                                 # there is no ring then: where it was
            at, radius = QtCore.QPointF(self.words.mapTo(self, self.words.rect().center())), self.words.height() / 2.4
        else:
            at = QtCore.QPointF(self.ring.mapTo(self, QtCore.QPoint(0, 0))) + self.ring.center
            radius = self.ring.lens
        left = self.sidebar.width() if self.sidebar.isVisible() else 0
        key = (id(self._art), self.size(), dpr, at.x(), at.y(), radius, left, C["key"], self.reading)
        if self._layer is None or self._layer[0] != key:
            self._layer = (key, art.paint(self.size(), dpr, at, radius, left, self._art, C, self.reading, STRIP))
        return self._layer

    def _show_art(self, picture: art.Art | None) -> None:
        if picture is None and self._art is None:
            return
        self.change_softly()
        self._art, self._art_since = picture, 0.0
        self.update()

    def _find_art(self, picture: QtGui.QImage | None) -> None:
        """Its cover, or else a picture from the folder. The last one stays until that is found."""
        if picture is not None:
            self._show_art(art.Art(picture))
        elif settings.get("art/folder"):
            self._from_folder(0)
        else:
            self._show_art(None)

    def _from_folder(self, turn: int) -> None:
        folder, path = settings.get("art/folder"), self._path
        self._art_looking = True

        def found(picture: art.Art | None) -> None:
            self._art_looking = False
            if self._closing:
                return
            if path != self._path or folder != settings.get("art/folder"):
                if self._art is None or not self._art.own:       # another song meanwhile, perhaps without one too
                    self._pictures_changed()
                return
            if picture is not None or not turn:                  # none at all: the snail
                self._show_art(picture)

        run_worker(lambda _progress, _cancelled: art.from_folder(folder, path, turn), found, lambda _msg: found(None))

    def _pictures_changed(self) -> None:
        """Another folder was chosen, or none."""
        if self._audio is None or (self._art is not None and self._art.own) or self._art_looking:
            return
        self._find_art(None)

    def _another_picture(self, playing: bool) -> None:
        if self._art is None or self._art.own or self._art_looking or not settings.get("art/change") or not playing:
            return
        self._art_since += self._ticker.interval() / 1000
        if self._art_since >= art.ANOTHER_S:
            self._from_folder(self._art.turn + 1)

    # --- the words of the song ---------------------------------------------------------------
    @property
    def reading(self) -> bool:
        return self._reading and self._words is not None and self._audio is not None

    _reading = False

    def _song_length(self) -> float:
        return self._audio.shape[1] / self._sr

    def _find_words(self) -> None:
        path, title, artist, seconds = self._path, self._title, self._artist, self._song_length()
        self._take_words(None, False)
        turn = self._words_turn

        def found(result: tuple) -> None:
            if turn == self._words_turn and not self._closing:   # not another song or words given meanwhile
                self._take_words(*result)

        run_worker(lambda _progress, _cancelled: lyrics.of(path, title, artist, seconds), found, lambda _msg: None)

    def _take_words(self, words: lyrics.Lyrics | None, mine: bool) -> None:
        self._words, self._words_mine = words, mine
        self._words_turn += 1
        self.words.set_lyrics(words)
        self.words.set_seconds(self.player.position_seconds)
        self._sync_reading()

    def _read(self, on: bool) -> None:
        if on == self._reading:
            return
        self.change_softly()
        self._reading = on
        self._sync_reading()
        self._tick()

    def _sync_reading(self) -> None:
        """The words take the place of everything but the play buttons."""
        has_song, reading = self._audio is not None, self.reading
        self.words.setVisible(reading)
        self.ring.setVisible(not reading)
        self.controls.setVisible(has_song and not reading)
        self.dock.setVisible(has_song and not reading)
        self.add_btn.setVisible(not reading)
        name = "Close the lyrics" if reading else "Lyrics" if self._words is not None else "Add lyrics"
        self.lyrics_btn.set_state("lyrics", f"{name} (Ctrl+L)", reading)
        self.update()

    def _go_to_line(self, seconds: float) -> None:
        self._seek(seconds / self._song_length())

    def _lyrics_pressed(self) -> None:
        if self._audio is None:
            return
        if self._words is not None:
            self._read(not self._reading)
            return
        menu = soft_menu(QtWidgets.QMenu(self))
        self._add_lyrics_actions(menu)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.lyrics_btn.mapToGlobal(QtCore.QPoint(0, -menu.sizeHint().height() - 4)))

    def _add_lyrics_actions(self, menu: QtWidgets.QMenu) -> None:
        menu.addAction("Choose a lyrics file…", self._choose_lyrics).setToolTip(".lrc or text")
        copied = lyrics.parse(QtGui.QGuiApplication.clipboard().text()[:lyrics.LARGEST])
        menu.addAction("Paste the lyrics you copied", self._paste_lyrics).setEnabled(copied is not None)
        if self._words is not None and self._words_mine:
            menu.addAction("Remove the lyrics", self._remove_lyrics)

    def _choose_lyrics(self) -> None:
        kinds = " ".join(f"*{k}" for k in lyrics.KINDS)
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, f"Lyrics of {self._shown}", os.path.dirname(self._path), f"Lyrics ({kinds});;All files (*)")
        if path:
            self._lyrics_from(path)

    def _lyrics_from(self, path: str) -> None:
        self._give_lyrics(lyrics.read(path), f"There are no lyrics in {os.path.basename(path)}.")

    def _paste_lyrics(self) -> None:
        self._give_lyrics(QtGui.QGuiApplication.clipboard().text(), "There are no lyrics in what you copied.")

    def _give_lyrics(self, text: str | None, wrong: str) -> None:
        if text is None or lyrics.parse(text) is None:
            say(self, "Lyrics", wrong)
        elif not lyrics.keep(self._title, self._artist, self._song_length(), text):
            say(self, "Lyrics", "The lyrics couldn't be saved. Is the disk full?")
        else:
            self._take_words(lyrics.parse(text), True)
            self._read(True)

    def _remove_lyrics(self) -> None:
        lyrics.remove(self._title, self._artist, self._song_length())
        self._read(False)
        self._find_words()

    # --- your own sounds -----------------------------------------------------------------------
    def _sound_named(self, name: str) -> Params:
        return Params() if name == "Original" else PRESETS.get(name) or self._my_sounds.get(name) or Params()

    def _fill_sounds(self) -> None:
        """A button for each sound you saved, after the included ones."""
        for name in [n for n in self._my_sounds if n in self.preset_buttons]:
            button = self.preset_buttons.pop(name)
            self._chips.removeWidget(button)
            button.deleteLater()
            if hasattr(self, "_sound_actions"):
                self.sound_menu.removeAction(self._sound_actions.pop(name))
        self._my_sounds = sounds.all()
        for name in self._my_sounds:
            b = set_role(QtWidgets.QPushButton(name.replace("&", "&&")), "kind", "chip")
            b.setCheckable(True)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
            b.clicked.connect(lambda _=False, n=name: self._apply_preset(n))
            self._chips.addWidget(b)
            self.preset_buttons[name] = b
            if hasattr(self, "_sound_actions"):
                self._add_sound_action(self.sound_menu, name)

    def _sync_keep_sound(self) -> None:
        """A way to keep this sound, or to let go of one of yours."""
        on = next((n for n, b in self.preset_buttons.items() if b.isChecked()), None)
        self.keep_sound_btn.setVisible(on is None or on in self._my_sounds)
        self.keep_sound_btn.setText("Save this sound" if on is None else "Delete this sound")
        self.keep_sound_btn.setToolTip("Keep how it sounds now under a name of your own" if on is None
                                       else f"Delete the sound “{on}”")

    def _keep_sound(self) -> None:
        on = next((n for n in self._my_sounds if self.preset_buttons[n].isChecked()), None)
        if on is not None:
            if not sounds.forget(on):
                self._notify("That sound couldn't be deleted.")
        else:
            name = self._ask_name("Save this sound", "Name of the sound", "Save sound", sounds.LONGEST)
            if not name:
                return
            if not sounds.keep(name, self.params):
                self._notify("That sound couldn't be saved.")
        self._fill_sounds()
        self._sync_controls()

    def _ask_name(self, title: str, hint: str, ok: str, longest: int = 60) -> str:
        """A small window that asks for a name; "" if there is none."""
        dialog = QtWidgets.QDialog(self)
        dialog.setWindowTitle(title)
        lay = QtWidgets.QVBoxLayout(dialog)
        keep_small(dialog)
        lay.setContentsMargins(24, 22, 24, 18)
        lay.setSpacing(16)
        edit = QtWidgets.QLineEdit()
        edit.setPlaceholderText(hint)
        edit.setMaxLength(longest)
        edit.setMinimumWidth(300)
        lay.addWidget(edit)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        cancel = QtWidgets.QPushButton("Cancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(dialog.reject)
        save = set_role(QtWidgets.QPushButton(ok), "kind", "primary")
        save.setDefault(True)
        save.setEnabled(False)
        save.clicked.connect(dialog.accept)
        edit.textChanged.connect(lambda text: save.setEnabled(bool(text.strip())))
        row.addWidget(cancel)
        row.addWidget(save)
        lay.addLayout(row)
        self._dress_dialog(dialog)
        return edit.text().strip() if run(dialog) else ""

    # --- playlists, and the menus of a song ----------------------------------------------------
    def _new_list(self, songs: list[str]) -> None:
        name = self._ask_name("New playlist", "Name of the playlist", "Make playlist")
        if not name:
            return
        path = places.new_list(name, songs)
        if not path:
            self._notify("That playlist couldn't be made.")
        elif songs:
            self._notify(f"Added to {self._place_name(path)}.", good=True)
        else:
            self._notify("Now right-click a song to add it.", good=True)

    def _add_to_list(self, path: str, song: str) -> None:
        songs = places.songs_of(path) or []
        if song not in songs and not places.store_list(path, [*songs, song]):
            self._notify(f"Couldn't add it to {self._place_name(path)}.")
            return
        self._notify(f"Added to {self._place_name(path)}.", good=True)
        self._list_changed(path)

    def _take_from_list(self, path: str, song: str) -> None:
        if not places.store_list(path, [s for s in places.songs_of(path) or [] if s != song]):
            self._notify(f"Couldn't change {self._place_name(path)}.")
        self._list_changed(path)

    def _list_changed(self, path: str) -> None:
        if path == self._queue_folder and (songs := places.songs_of(path)) is not None:
            self._update_queue(songs, self._missing & frozenset(songs))

    def _delete_list(self, path: str) -> None:
        name = self._place_name(path)
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "Delete playlist", "",
                                    QtWidgets.QMessageBox.StandardButton.Cancel, self)
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setText(f"Delete the playlist “{name}”? The songs stay where they are.")
        yes = box.addButton("Delete", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        title_bar_dark(box, not C["light"])
        run(box)
        if box.clickedButton() is not yes:
            return
        if QtCore.QFile.moveToTrash(path) or not os.path.exists(path):
            self.places.forget(path)
        else:
            self._notify(f"{name} couldn't be deleted.")

    def _add_song_actions(self, menu: QtWidgets.QMenu, song: str) -> None:
        lists = soft_menu(menu.addMenu("Add to a playlist"))
        for path in places.my_lists():
            lists.addAction(self._place_name(path).replace("&", "&&"), lambda p=path: self._add_to_list(p, song))
        if not lists.isEmpty():
            lists.addSeparator()
        lists.addAction("New playlist…", lambda: self._new_list([song]))
        here = self._queue_folder
        if self._queue and places.is_mine(here):
            menu.addAction(f"Remove from {self._place_name(here)}".replace("&", "&&"), lambda: self._take_from_list(here, song))
            menu.addAction("Delete this playlist…", lambda: self._delete_list(here))

    def _track_menu(self, at: QtCore.QPoint) -> None:
        row = self.tracks.indexAt(at).row()
        if not 0 <= row < len(self._queue):
            return
        song = self._queue[row]
        menu = soft_menu(QtWidgets.QMenu(self))
        if row != self._index:
            menu.addAction("Play next", lambda: self._play_next(song))
        loved = song in self.favourites
        menu.addAction("Remove from favourites" if loved else "Add to favourites", lambda: self._toggle_favourite(song))
        self._add_song_actions(menu, song)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(self.tracks.viewport().mapToGlobal(at))

    def _play_next(self, song: str) -> None:
        """After the one that plays now, once; the others keep their turn."""
        if song not in self._queue or self._index < 0:
            return
        row, order = self._queue.index(song), list(self._order or range(len(self._queue)))
        if row == self._index:
            return
        order.remove(row)
        order.insert(order.index(self._index) + 1, row)
        self._order = order
        self._notify(f"Next: {self.tracks.item(row).text()}", good=True)
        self._sync_queue()
        self._prefetch_next()

    def _show_song_menu(self) -> None:
        menu = soft_menu(QtWidgets.QMenu(self))
        self._add_song_actions(menu, self._path)
        words = soft_menu(menu.addMenu("Lyrics"))
        self._add_lyrics_actions(words)
        sleep = soft_menu(menu.addMenu(self._sleep_label()))
        for value, text in ((0, "Off"), *((m, f"In {m} minutes") for m in SLEEP), ("song", "After this song")):
            action = sleep.addAction(text, lambda v=value: self._set_sleep(v))
            action.setCheckable(True)
            action.setChecked(value == self._sleep if not self._sleep or self._sleep == "song" else value == self._sleep_set)
        menu.aboutToHide.connect(menu.deleteLater)
        size = menu.sizeHint()
        menu.popup(self.more_song_btn.mapToGlobal(QtCore.QPoint(self.more_song_btn.width() - size.width(), -size.height() - 4)))

    # --- sleep timer ---------------------------------------------------------------------------
    _sleep_set = 0                                   # the minutes that were chosen

    def _sleep_label(self) -> str:
        if not self._sleep:
            return "Sleep timer"
        if self._sleep == "song":
            return "Sleep timer: after this song"
        return f"Sleep timer: {max(1, round((self._sleep - time.monotonic()) / 60))} min left"

    def _set_sleep(self, value: int | str) -> None:
        self._sleep_set = value
        self._sleep = value if value in (0, "song") else time.monotonic() + value * 60
        self._sleeping.stop()
        self._quieter = 1.0
        self.player.set_volume(self.volume_btn.slider.value() / 100)
        if value:
            self._notify("The music stops after this song." if value == "song"
                         else f"The music stops in {value} minutes.", good=True)

    def _softer(self) -> None:
        """Turn the sound down, stop, and have it back as it was."""
        self._quieter -= 0.025
        if self._quieter > 0 and self.player.is_playing:
            self.player.set_volume(self.volume_btn.slider.value() / 100 * self._quieter)
            return
        self._stop()
        self._set_sleep(0)

    # --- searching the list --------------------------------------------------------------------
    def _search(self) -> None:
        if not self.sidebar.isVisible() or len(self._queue) < SEARCH_FROM:
            return
        opening = self.search_box.isHidden()
        self.search_box.setVisible(opening)
        if opening:
            self.search_box.setFocus()
        else:
            self.search_box.clear()
            self.setFocus()

    def _filter_tracks(self, text: str) -> None:
        wanted = text.casefold().split()
        for i in range(self.tracks.count()):
            name = f"{self.tracks.item(i).text()} {Path(self._queue[i]).stem}".casefold()
            self.tracks.item(i).setHidden(not all(w in name for w in wanted))

    def _build_moment_editor(self) -> QtWidgets.QWidget:
        """Timing for the selected moment. Times shown are as heard (after slowing down)."""
        box = QtWidgets.QFrame(objectName="editor")
        lay = QtWidgets.QVBoxLayout(box)
        lay.setContentsMargins(14, 10, 14, 12)
        lay.setSpacing(8)

        top = QtWidgets.QHBoxLayout()
        self.ed_dot = QtWidgets.QLabel()
        self.ed_dot.setFixedSize(12, 12)
        self.ed_effect = QtWidgets.QComboBox()
        for key, eff in EFFECTS.items():
            self.ed_effect.addItem(eff.label, key)
        self.ed_effect.activated.connect(
            lambda i: self._edit_moment(effect=self.ed_effect.itemData(i)))
        top.addWidget(self.ed_dot)
        top.addWidget(self.ed_effect)
        top.addStretch(1)
        for text, fn, tip in (
            ("Preview", self._preview_moment, "Play from just before this effect"),
            ("Remove", self._remove_moment, "Remove this effect (Delete)"),
        ):
            b = set_role(QtWidgets.QPushButton(text), "kind", "link")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            top.addWidget(b)
        lay.addLayout(top)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        self.ed_start, self.ed_end = TimeEdit(), TimeEdit()
        for label, edit, field in (("From", self.ed_start, "start"), ("to", self.ed_end, "end")):
            row.addWidget(set_role(QtWidgets.QLabel(label), "role", "muted"))
            edit.edited.connect(lambda heard, f=field: self._set_moment_time(f, heard))
            row.addWidget(edit)
            now = set_role(QtWidgets.QPushButton("Now"), "kind", "link")
            now.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            now.setToolTip(f"Set the {'start' if field == 'start' else 'end'} to where the song is playing")
            now.clicked.connect(lambda _=False, f=field: self._set_moment_time(
                f, self.player.position_seconds / self.params.speed))
            row.addWidget(now)
            row.addSpacing(8)
        row.addStretch(1)
        row.addWidget(set_role(QtWidgets.QLabel("Fade"), "role", "muted"))
        self.ed_fade = QtWidgets.QDoubleSpinBox()
        self.ed_fade.setRange(0.0, 5.0)
        self.ed_fade.setSingleStep(0.1)
        self.ed_fade.setDecimals(1)
        self.ed_fade.setSuffix(" s")
        self.ed_fade.setFixedWidth(72)
        self.ed_fade.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.ed_fade.setToolTip("How long the effect takes to fade in and out")
        self.ed_fade.valueChanged.connect(lambda v: self._edit_moment(fade=v * self.params.speed))
        row.addWidget(self.ed_fade)
        lay.addLayout(row)
        self.editor = box
        self._moment: int | None = None
        self._notices = 0
        box.hide()
        return box

    def _toggle_more(self, on: bool) -> None:
        self.more.setVisible(on)

    # --- song state ------------------------------------------------------------------------
    def _set_song_state(self, state: str) -> None:
        has_song = state == "loaded" or self._audio is not None
        if state == "loading" and has_song and self._target is not None:       # the player stays, and says what comes
            path = self._target[0]
            self._show_name(self._shown_name(Path(path).stem), "Opening…")
            tip(self.subtitle, path)
            state = "loaded"
        elif state == "loaded" and self._audio is not None:
            self._show_name(self._shown, self._under)
            tip(self.subtitle, self._path)
        self.song_stack.setCurrentWidget(self._pages[state])
        self.mini_btn.setVisible(has_song)
        self.song_btn.setVisible(has_song)
        self._sync_reading()                     # first launch: one clear starting action
        self._sync_sidebar()
        self.update()
        self.save_btn.setEnabled(has_song)

    def _show_name(self, name: str, under: str) -> None:
        # A word longer than the window still has to wrap somewhere.
        self.title_label.setText(re.sub(r"(\S{24})(?=\S)", "\\1\u200b", name))
        self.subtitle.setText(under)

    def _sync_sidebar(self) -> None:
        self.sidebar.setVisible(bool(self._queue) and self._audio is not None and self.width() >= SIDEBAR_FROM)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "sidebar"):
            self._sync_sidebar()
            self._wake_scene()                       # the larger part is still empty
        self.place_grips()

    def _choose_song(self) -> None:
        dlg = LibraryDialog(self)
        self._dress_dialog(dlg)
        if run(dlg) and dlg.chosen:
            self._open(dlg.chosen)

    def _choose_folder(self) -> None:
        folder = ask_folder(self)
        if folder:
            self._open(folder)

    def _open(self, path: str) -> None:
        """A song on its own, or a folder to play from the top."""
        path = os.path.abspath(path)
        if not os.path.exists(path):
            say(self, "Not there", f"{os.path.basename(path)} isn't there any more.")
            return
        if Path(path).suffix.lower() in lyrics.KINDS:
            if self._audio is None:
                say(self, "Lyrics", "Open the song first, then add its lyrics.", QtWidgets.QMessageBox.Icon.Information)
            else:
                self._lyrics_from(path)
            return
        if places.is_list(path):
            self._go_to(self.places.get(path) or Place(path))
            return
        if os.path.isdir(path):
            songs = folder_songs(path)
            if not songs:
                say(self, "No songs here", f"There are no audio files in {pretty_dir(path)}.",
                    QtWidgets.QMessageBox.Icon.Information)
                return
            set_last_folder(path)
            self._set_queue(songs, path)
            self._play_at(self._order[0] if self._order else 0, skip=1)
            return
        # A single song: its album (the songs in its folder) goes in the sidebar.
        folder = os.path.dirname(path)
        songs = folder_songs(folder, recursive=False)
        norm = [os.path.normcase(os.path.abspath(x)) for x in songs]
        key = os.path.normcase(path)
        if key not in norm:
            songs, norm = [path], [key]
        self._set_queue(songs, folder, whole=False)
        self._index = norm.index(key)
        self._reshuffle()
        self._play_at(self._index)

    def open_external(self, path: str) -> None:
        """A song or folder opened from the file manager while the app is already running."""
        self.bring_forward()
        if path:
            self._open(path)

    # --- where you were, folders and favourites --------------------------------------------
    def resume(self) -> None:
        """At the start: the last place, the same song at the same second, ready to play. After an update it
        plays on."""
        play = self.updates.play_on()
        place = next((p for p in self.places.all() if p.folder or len(self.favourites)), None)
        if place is not None:
            self.loading_label.setText(f"Opening {self._place_name(place.folder)}…")
            self._set_song_state("loading")
            self._go_to(place, start=play)

    def _place_name(self, folder: str) -> str:
        if places.is_list(folder):
            return Path(folder).stem
        return (os.path.basename(folder.rstrip("\\/")) or folder) if folder else "Favourites"

    def _go_to(self, place: Place, start: bool = True) -> None:
        """Go on in a folder or the favourites where it stopped. The disk is asked in the background: one that
        isn't connected can take long to say so."""
        self._going, self._waiting = place, None
        loved = self.favourites.paths()

        def look(_progress, _cancelled) -> tuple:
            if not place.folder:
                return loved, places.missing(loved)
            if places.is_list(place.folder):
                songs = places.songs_of(place.folder)
                return songs, places.missing(songs or [])
            if not os.path.isdir(place.folder):
                return None, frozenset()
            songs = folder_songs(place.folder, place.whole)
            if place.song not in songs and os.path.isfile(place.song):
                songs = [place.song]                 # not a kind of file the list shows: opened on its own
            return songs, frozenset()

        run_worker(look, lambda found: self._arrived(place, start, *found),
                   lambda _msg: self._arrived(place, start, None, frozenset()))

    def _arrived(self, place: Place, start: bool, songs: list[str] | None, missing: frozenset[str]) -> None:
        if self._going is not place or self._closing:
            return                                   # something else was chosen meanwhile
        self._going = None
        if songs:
            index = spot(songs, place.song, place.folder)
            self._set_queue(songs, place.folder, place.whole, missing)
            self._index = index
            self._reshuffle()
            self._play_at(index, skip=1, start=start, at=place.at if songs[index] == place.song else 0.0)
            return
        name = self._place_name(place.folder)
        text = (f"{name} isn't there right now. If it is on another disk, connect it." if songs is None
                else f"There are no songs in {name} right now.")
        if start:
            self._offer_to_forget(place, text)
        elif self._audio is None:
            self._waiting = place                    # looked for again when the window comes to the front
            self.empty_error.setText(text)
            self.empty_error.show()
            self._set_song_state("empty")

    def _offer_to_forget(self, place: Place, text: str) -> None:
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Information, NAME, "", parent=self)
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setText(text)
        box.addButton(QtWidgets.QMessageBox.StandardButton.Ok)
        forget = box.addButton("Take it off the list", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        title_bar_dark(box, not C["light"])
        run(box)
        if box.clickedButton() is forget:
            self.places.forget(place.folder)

    def _remember_place(self) -> None:
        """Note which song is playing and how far it is."""
        self._kept = time.monotonic()
        if not 0 <= self._index < len(self._queue):
            return
        song, at = ((self._target[0], self._start_at) if self._target is not None
                    else (self._path, self.player.position_seconds))
        if song == self._queue[self._index]:
            self.places.remember(Place(self._queue_folder, self._whole, song, round(at, 1)))

    def _show_places(self, button: QtWidgets.QWidget) -> None:
        """The menu with the favourites and the last folders. Before there are any: straight to choosing one."""
        if not self.places.folders() and not len(self.favourites) and not places.my_lists():
            self._choose_folder()
            return
        menu = self._places_menu()
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(button.mapToGlobal(QtCore.QPoint(0, button.height() + 4)))

    def _places_menu(self) -> QtWidgets.QMenu:
        menu = soft_menu(QtWidgets.QMenu(self))
        menu.setToolTipsVisible(True)

        def add(name: str, folder: str, tip_text: str = "") -> QtGui.QAction:
            action = menu.addAction(name.replace("&", "&&"), lambda: self._choose_place(folder))
            action.setCheckable(True)
            action.setChecked(bool(self._queue) and folder == self._queue_folder)
            action.setToolTip(tip_text)
            return action

        loved = len(self.favourites)
        add(f"Favourites ({loved})" if loved else "Favourites (press the heart on a song)", "").setEnabled(bool(loved))
        for path in places.my_lists():
            add(self._place_name(path), path)
        menu.addAction("New playlist…", lambda: self._new_list([]))
        menu.addSeparator()
        folders = [p.folder for p in self.places.folders() if not places.is_mine(p.folder)]
        names = [self._place_name(f) for f in folders]
        for folder, name in zip(folders, names):
            if names.count(name) > 1:                # two called the same: say where each one is
                name = f"{name} ({os.path.dirname(folder.rstrip(chr(92) + '/'))})"
            add(name if len(name) <= 48 else name[:47] + "…", folder, folder)
        menu.addSeparator()
        menu.addAction("Open a folder…", self._choose_folder)
        if self.places.can_bring_back():
            menu.addAction("Bring back the cleared folders", self.places.bring_back)
        elif any(f != self._queue_folder for f in folders):
            menu.addAction("Clear these folders", lambda: self.places.clear(self._queue_folder))
        return menu

    def _choose_place(self, folder: str) -> None:
        if self._queue and folder == self._queue_folder and self._going is None:
            return                                   # already there
        self._go_to(self.places.get(folder) or Place(folder))

    def _toggle_favourite(self, path: str) -> None:
        if not path:
            return
        if not self.favourites.toggle(path):
            self._notify("Couldn't save your favourites.")
        self._mark_rows()                            # in the favourites a song without its heart stays until you
        self._show_heart()                           # leave them, so pressing it again brings it back

    def _show_heart(self) -> None:
        loved = bool(self._path) and self._path in self.favourites
        self.heart_btn.set_state("heart", "Remove from favourites (F)" if loved else "Add to favourites (F)", loved)

    def _check_files(self) -> None:
        """The window came to the front: were songs added to the folder or taken out of it meanwhile?"""
        if self._closing or self._looking or time.monotonic() - self._looked < LOOK_AGAIN:
            return
        if self._waiting is not None and self._audio is None:
            self._looked = time.monotonic()
            self._go_to(self._waiting, start=False)
            return
        queue, folder, whole = self._queue, self._queue_folder, self._whole
        if not queue or self._going is not None or any(Path(p).suffix.lower() not in AUDIO_EXTS for p in queue[:1]):
            return
        self._looking = True

        def look(_progress, _cancelled) -> tuple:
            if places.is_list(folder):
                songs = places.songs_of(folder)
                return (queue if songs is None else songs), places.missing(queue if songs is None else songs)
            if folder and os.path.isdir(folder):
                return folder_songs(folder, whole), frozenset()
            return queue, places.missing(queue)      # the favourites, or a folder that is gone for now

        def seen(found: tuple | None) -> None:
            self._looking, self._looked = False, time.monotonic()
            if found is not None and self._queue is queue and not self._closing:
                self._update_queue(*found)

        run_worker(look, seen, lambda _msg: seen(None))

    def _update_queue(self, songs: list[str], missing: frozenset[str]) -> None:
        """The same place with songs added or gone. What plays now plays on, and keeps its spot."""
        now = self._queue[self._index] if 0 <= self._index < len(self._queue) else None
        if now is not None and now not in songs:
            songs = list(songs)
            songs.insert(min(self._index, len(songs)), now)
            missing = missing | {now}
        if songs == self._queue and missing == self._missing:
            return
        if songs != self._queue:
            order = [self._queue[i] for i in self._order]
            self._queue, self._index = songs, songs.index(now) if now is not None else -1
            if order:                                # shuffled: new songs go in among those still to come
                row = {p: i for i, p in enumerate(songs)}
                kept = [row[p] for p in order if p in row]
                since = kept.index(self._index) + 1 if self._index in kept else 0
                for i in sorted(set(row.values()) - set(kept)):
                    kept.insert(random.randint(since, len(kept)), i)
                self._order = kept
            self._count_numbers()
        self._missing = missing
        bar = self.tracks.verticalScrollBar()
        at = bar.value()
        self._sync_queue()
        bar.setValue(at)
        self._sync_sidebar()
        if self.player.is_playing:
            self._prefetch_next()

    def _count_numbers(self) -> None:
        numbered = sum(bool(TRACK_NUMBER.match(os.path.basename(p))) for p in self._queue)
        self._numbered = numbered > max(1, len(self._queue) / 2)

    def _set_queue(self, songs: list[str], folder: str, whole: bool = True,
                   missing: frozenset[str] = frozenset()) -> None:
        self._remember_place()                       # of the folder being left
        self._queue, self._queue_folder, self._index = songs, folder, -1
        self._whole, self._missing = whole, missing
        self._going = self._waiting = None
        self._looked = time.monotonic()
        self._count_numbers()
        self._prefetched = None
        self._skipped = 0
        self._reshuffle()
        self._sync_queue()                           # the list shows what a click will play

    # One song is decoded at a time. _target is the song wanted now: clicking another one while
    # the first still loads just changes the target, and whatever finishes first is checked
    # against it. A finished song nobody waits for is kept if it is the next one.
    def _play_at(self, index: int, skip: int = 0, start: bool = True, at: float = 0.0) -> None:
        """Open and play a song, from `at` seconds. If it can't be read: 0 says so, 1 goes on to the one
        after it, -1 to the one before."""
        if not 0 <= index < len(self._queue):
            return
        self._start_when_ready, self._start_at = start, at
        self._index = index
        path = self._queue[index]
        self._interrupted = self._interrupted or self.player.is_playing
        self.player.pause()
        self.player.ended = False
        if self._prefetched is not None and self._prefetched[0] == path:
            result, self._prefetched, self._target = self._prefetched, None, None
            self._on_loaded(result)
            return
        self._target = (path, skip)
        self.loading_label.setText(f"Opening {os.path.basename(path)}…")
        self._set_song_state("loading")
        self._mark_track()
        if self._decoding is None:
            self._decode(path)

    def _decode(self, path: str, ahead: bool = False) -> None:
        self._decoding = path

        def job(progress, cancelled):
            if ahead and not worth_preparing(path):
                return None
            audio, sr = load_audio(path)
            return path, compact(path, audio), sr, read_tags(path), loudness(audio), cover.read(path)

        run_worker(job, lambda result: self._decoded(path, result), lambda msg: self._decoded(path, None, msg))

    def _decoded(self, path: str, result: tuple | None, error: str = "") -> None:
        give_back_memory()
        self._decoding = None
        if self._closing:
            return
        if self._target is None:                     # prepared ahead of time
            following = self._following()
            if result is not None and following is not None and self._queue[following] == path:
                self._prefetched = result
            return
        wanted, skip = self._target
        if wanted != path or (result is None and not error):
            self._decode(wanted)
            return
        self._target = None
        if result is not None:
            self._on_loaded(result)
        else:
            self._on_load_failed(path, error, skip)

    def _prefetch_next(self) -> None:
        following = self._following()
        if following is None or self._decoding is not None or self._audio is None:
            return
        path = self._queue[following]
        have = self._prefetched is not None and self._prefetched[0] == path
        if not have and path != self._path:
            self._prefetched = None
            self._decode(path, ahead=True)

    # --- play order -----------------------------------------------------------------------
    def _following(self) -> int | None:
        """The song after this one, or None at the end."""
        return self._neighbour(1)

    def _neighbour(self, step: int) -> int | None:
        n = len(self._queue)
        if not 0 <= self._index < n:
            return None
        order = self._order or range(n)
        at = order.index(self._index) + step
        if settings.get("play/repeat") == "all":
            return order[at % n]
        return order[at] if 0 <= at < n else None

    def _reshuffle(self) -> None:
        """A new random order that starts with the song playing now, so none is missed."""
        self._order = []
        if settings.get("play/shuffle"):
            rest = [i for i in range(len(self._queue)) if i != self._index]
            random.shuffle(rest)
            self._order = ([self._index] if self._index >= 0 else []) + rest

    def _toggle_shuffle(self) -> None:
        settings.put("play/shuffle", not settings.get("play/shuffle"))
        self._reshuffle()
        self._modes_changed()

    def _cycle_repeat(self) -> None:
        modes = ["off", "all", "one"]
        now = settings.get("play/repeat")
        settings.put("play/repeat", modes[(modes.index(now) + 1) % 3] if now in modes else "off")
        self._modes_changed()

    def _set_loop(self, status: str) -> None:
        for mode, name in LOOPS.items():
            if name == status and mode != settings.get("play/repeat"):
                settings.put("play/repeat", mode)
                self._modes_changed()

    def _modes_changed(self) -> None:
        self._sync_modes()
        self._sync_queue()
        self._prefetch_next()

    def _sync_modes(self) -> None:
        shuffle, repeat = settings.get("play/shuffle"), settings.get("play/repeat")
        self.shuffle_btn.set_state("shuffle", "Shuffle: on" if shuffle else "Shuffle: off", shuffle)
        self.repeat_btn.set_state(
            "repeat_one" if repeat == "one" else "repeat",
            {"all": "Repeat: the whole album", "one": "Repeat: this song"}.get(repeat, "Repeat: off"),
            repeat in ("all", "one"))

    def _set_volume(self, v: float) -> None:
        self.player.set_volume(v)
        self._remember_volume.start()

    def _store_volume(self) -> None:
        settings.put("play/volume", self.volume_btn.slider.value() / 100)

    def _next(self) -> None:
        following = self._following()
        if following is not None:
            self._step_to(following, 1)

    def _step_to(self, index: int, skip: int) -> None:
        if index == self._index and self._target is None and self._audio is not None:
            self.player.seek(0)                      # the only song: again, keeping its moments
            self._start_playing()
        else:
            self._play_at(index, skip)

    def _previous(self) -> None:
        # Like any music player: a few seconds in, "previous" goes back to the start of the song.
        before = self._neighbour(-1)
        late = self._target is None and self.player.position_seconds / self.params.speed > 3
        if self._audio is not None and (late or before is None):
            self._seek(0)
        elif before is not None:
            self._step_to(before, -1)

    def _sync_queue(self) -> None:
        many = len(self._queue) > 1
        self.prev_btn.setVisible(many)
        self.next_btn.setVisible(many)
        self.shuffle_btn.setVisible(many)
        self.next_btn.setEnabled(self._following() is not None)
        # Sidebar: rebuild the list only when its songs changed; otherwise just move the mark.
        if self._listed != (self._queue_folder, *self._queue):
            self._listed = (self._queue_folder, *self._queue)
            self.tracks.clear()
            for path in self._queue:
                item = QtWidgets.QListWidgetItem(self._shown_name(Path(path).stem))
                tip(item, path)
                self.tracks.addItem(item)
            self.album_label.setText(self._place_name(self._queue_folder) if self._queue else "")
            tip(self.album_label, self._queue_folder)
            self.count_label.setText(f"{len(self._queue)} song{'s' if len(self._queue) != 1 else ''}")
            self.search_btn.setVisible(len(self._queue) >= SEARCH_FROM)
            if len(self._queue) < SEARCH_FROM:
                self.search_box.hide()
            self._filter_tracks(self.search_box.text() if not self.search_box.isHidden() else "")
        self._mark_track()

    def _shown_name(self, stem: str) -> str:
        """"03 - Song" shows as "Song", if the files here are numbered: "7 Rings" on its own is a title."""
        sure = re.match(r"^\s*(0\d+|\d{1,3}\s*[-._)])\s", stem)
        return TRACK_NUMBER.sub("", stem) if sure or self._numbered else stem

    def _mark_track(self) -> None:
        self._mark_rows()
        if self._listed == (self._queue_folder, *self._queue) and 0 <= self._index < self.tracks.count():
            self.tracks.setCurrentRow(self._index)
            self.tracks.scrollToItem(self.tracks.item(self._index))

    def _mark_rows(self) -> None:
        """Which one plays, which are favourites, which aren't there. Leaves the list where it is scrolled to."""
        if self._listed != (self._queue_folder, *self._queue):
            return                                   # the list still shows the previous album
        for i in range(self.tracks.count()):
            item, path = self.tracks.item(i), self._queue[i]
            item.setData(PLAYING_ROLE, i == self._index)
            item.setData(LOVED_ROLE, path in self.favourites)
            item.setData(GONE_ROLE, path in self._missing)

    def _on_loaded(self, result) -> None:
        path, audio, sr, (title, artist), peaks, picture = result
        self._audio, self._sr = audio, sr
        self._path, self._title, self._artist = path, title, artist
        self._skipped = 0
        self._interrupted = False
        self._shown = shown = self._shown_name(title) if title == Path(path).stem else title
        self._under = artist or os.path.basename(os.path.dirname(path)) or os.path.basename(path)
        self._moment = None
        self.params = replace(self.params, moments=())     # moments belong to a song; the sound carries on
        self.player.set_params(self.params)
        at, self._start_at = self._start_at, 0.0
        self.player.load(audio, sr, at if at < audio.shape[1] / sr - 3 else 0.0)     # not just the last note
        self.wave.set_peaks(peaks)
        self.ring.set_peaks(peaks)
        self._find_art(picture)
        self._find_words()
        self._missing -= {path}
        self._show_heart()
        self._sync_controls()
        if not self.saving():
            self.save_stack.setCurrentIndex(0)
        self.empty_error.hide()
        self._set_song_state("loaded")
        self._sync_queue()
        self.media_controls.set_song(shown, artist, os.path.basename(os.path.dirname(path)), picture and picture.scaled(
            512, 512, QtCore.Qt.AspectRatioMode.KeepAspectRatio, QtCore.Qt.TransformationMode.SmoothTransformation))
        self.media_controls.start()
        if self._start_when_ready:
            self._start_playing()
        else:
            self._notify("")
        self._tick()
        self.media_keys.start()
        self._remember_place()
        if self._start_when_ready:                   # otherwise once play is pressed
            self._prefetch_next()

    def _start_playing(self) -> None:
        self._ticker.setInterval(33)                  # show it at once
        ok = self.player.play()
        if not ok:
            self.player.ended = False                 # don't try again on every tick
        self._device_notice(ok)

    def _device_notice(self, ok: bool) -> None:
        self._notify("" if ok else "No speakers or headphones found. Connect some and press play.")

    def _notify(self, text: str, good: bool = False) -> None:
        """good: only news, gone after a moment."""
        self._notices += 1
        set_role(self.notice, "role", "muted" if good else "error")
        self.notice.style().unpolish(self.notice)
        self.notice.style().polish(self.notice)
        if good:
            QtCore.QTimer.singleShot(4000, self, lambda n=self._notices: n == self._notices and self._notify(""))
        self.notice.setText(text)
        self.notice.setVisible(bool(text))

    def _on_load_failed(self, path: str, msg: str, skip: int = 0) -> None:
        self.player.ended = False
        self._skipped += 1
        gone = msg == GONE
        if gone:
            self._missing |= {path}
        other = self._neighbour(skip) if skip else None
        if other is not None and self._skipped < len(self._queue):
            self._play_at(other, skip, self._start_when_ready)       # unreadable file in an album: skip it
            return
        self._skipped = 0
        # Back to the song that was open, if it is part of this album.
        self._index = self._queue.index(self._path) if self._path in self._queue else -1
        self._set_song_state("loaded" if self._audio is not None else "empty")
        self._sync_queue()
        interrupted, self._interrupted = self._interrupted, False
        text = (f"{os.path.basename(path)} isn't there right now." if gone
                else f"Couldn't open {os.path.basename(path)}.\n{msg}")
        if self._audio is None:
            self.empty_error.setText(text)
            self.empty_error.show()
        elif skip or gone:                                  # nothing is broken: no pop-up
            if interrupted and self._start_when_ready and self._index >= 0:
                self._start_playing()                       # Next led nowhere: the music goes on
            self._notify(text)
        else:
            say(self, "Couldn't open that song", text)

    # --- params ----------------------------------------------------------------------------
    def _set(self, **changes) -> None:
        self.params = replace(self.params, **changes)
        self.player.set_params(self.params)
        self._sync_controls()
        self._remember.start()

    def _apply_preset(self, name: str) -> None:
        self.params = replace(self._sound_named(name), keep_pitch=self.params.keep_pitch, moments=self.params.moments)
        self.player.set_params(self.params)
        self._sync_controls()
        self._remember.start()

    def _sync_controls(self) -> None:
        p = self.params
        self.speed.set_value(p.speed)
        self.reverb.set_value(p.reverb)
        self.bass.set_value(p.bass)
        self.pitch.set_value(p.pitch)
        for w, v in ((self.keep_pitch, p.keep_pitch), *(
            (self.fx_buttons[k], getattr(p, k)) for k in self.fx_buttons
        )):
            w.blockSignals(True)
            w.setChecked(v)
            w.blockSignals(False)
        for name, b in self.preset_buttons.items():
            b.setChecked(p.same_sound(self._sound_named(name)))
        self._sync_keep_sound()
        if hasattr(self, "sound_menu"):
            self._sync_sound_menu()
        # Open "More" if something in it is in use, so nothing active is hidden.
        if (p.pitch or not p.keep_pitch or p.underwater or p.telephone or p.eightd) and not self.more_btn.isChecked():
            self.more_btn.setChecked(True)
        if self.save_stack.currentIndex() == 2:      # settings changed since the last save
            self.save_stack.setCurrentIndex(0)
        self._sync_moments()

    # --- moments (effects on part of the song) ---------------------------------------------
    def _sync_moments(self) -> None:
        moments = self.params.moments
        total = self._audio.shape[1] / self._sr if self._audio is not None else 1.0
        if self._moment is not None and self._moment >= len(moments):
            self._moment = None
        self.lane.set_state(moments, total, self._moment)
        bands = [(m.start / total, m.end / total, EFFECTS[m.effect].color) for m in moments]
        self.wave.set_bands(bands)
        self.ring.set_bands(bands)
        self.wave.setVisible(bool(moments))
        self.editor.setVisible(self._moment is not None)
        if self._moment is None:
            return
        m, speed = moments[self._moment], self.params.speed
        self.ed_dot.setStyleSheet(f"background: {EFFECTS[m.effect].color}; border-radius: 6px;")
        self.ed_effect.setCurrentIndex(self.ed_effect.findData(m.effect))
        self.ed_start.set_seconds(m.start / speed)
        self.ed_end.set_seconds(m.end / speed)
        self.ed_fade.blockSignals(True)
        self.ed_fade.setValue(m.fade / speed)
        self.ed_fade.blockSignals(False)

    def _set_moments(self, moments: tuple) -> None:
        self._set(moments=tuple(moments))

    def _select_moment(self, index: int | None) -> None:
        self._moment = index
        self._sync_moments()

    def _add_moment(self, effect: str) -> None:
        if self._audio is None:
            return
        total = self._audio.shape[1] / self._sr
        length = min(NEW_MOMENT_SECONDS * self.params.speed, total)
        start = self.player.position_seconds
        end = min(start + length, total)
        start = max(0.0, end - length)
        self._moment = len(self.params.moments)
        self._set(moments=self.params.moments + (Moment(effect, round(start, 1), round(end, 1), DEFAULT_FADE),))

    def _edit_moment(self, **changes) -> None:
        if self._moment is None:
            return
        ms = list(self.params.moments)
        ms[self._moment] = replace(ms[self._moment], **changes)
        self._set(moments=tuple(ms))

    def _set_moment_time(self, field: str, heard_seconds: float) -> None:
        """Start/end typed or picked in heard time; kept at least 0.5 s apart."""
        if self._moment is None or self._audio is None:
            return
        total = self._audio.shape[1] / self._sr
        m = self.params.moments[self._moment]
        t = round(min(max(heard_seconds * self.params.speed, 0.0), total), 2)
        length = m.end - m.start
        if field == "start":
            if t > m.end - MomentLane.MIN_LEN:          # past the end: move the whole moment
                t = min(t, total - length)
                self._edit_moment(start=t, end=round(t + length, 2))
            else:
                self._edit_moment(start=t)
        else:
            if t < m.start + MomentLane.MIN_LEN:        # before the start: move it back
                t = max(t, length)
                self._edit_moment(start=round(t - length, 2), end=t)
            else:
                self._edit_moment(end=t)

    def _remove_moment(self) -> None:
        if self._moment is None:
            return
        ms = list(self.params.moments)
        del ms[self._moment]
        self._moment = None
        self._set(moments=tuple(ms))

    def _preview_moment(self) -> None:
        if self._moment is None or self._audio is None:
            return
        m = self.params.moments[self._moment]
        lead_in = 2.0 * self.params.speed                     # 2 s heard before it starts
        self.player.seek(max(0.0, m.start - lead_in) / (self._audio.shape[1] / self._sr))
        self._start_playing()

    # --- transport -------------------------------------------------------------------------
    def _toggle_play(self) -> None:
        if self._target is not None:                         # still being opened: play it then, or not
            if self._audio is not None:                      # (the first song: nothing would show it)
                self._start_when_ready = not self._start_when_ready
        elif self._audio is not None:
            self._device_notice(self.player.toggle())
            if self.player.is_playing:
                self._prefetch_next()
            else:
                self._remember_place()
        self._tick()

    def _nudge(self, seconds: float) -> None:
        if self._audio is None:
            return
        total = self.player.source_seconds
        src = self.player.position_seconds + seconds * self.params.speed
        self._seek(src / total if total else 0)

    def _heard_seconds(self) -> float:
        return self.player.position_seconds / self.params.speed

    def _seek(self, fraction: float) -> None:
        self.player.seek(fraction)
        self.media_controls.jumped()
        self._tick()                                         # show it now, not at the next look

    def _stop(self) -> None:
        self._start_when_ready = False
        self.player.pause()
        self._remember_place()
        self._tick()

    def _tick(self) -> None:
        now = time.monotonic()
        if self._sleep and self._sleep != "song" and not self.player.is_playing:
            self._sleep += now - self._ticked                # it waits with the music
        self._ticked = now
        if self._audio is None:
            self._ticker.setInterval(250)
            return
        self.player.rest()
        if self._target is None:
            if self.player.ended:
                self.player.ended = False                    # decide once what comes next
                if self._after_song():
                    return
            elif not self.player.check_output():
                self._device_notice(False)
            elif self.player.broken:
                self.player.broken = False
                self._notify("Something went wrong with the sound. Press play to go on.")
            elif self.player.is_playing and time.monotonic() - self._kept > KEEP_EVERY:
                self._remember_place()
        if self._sleep and self._sleep != "song" and time.monotonic() >= self._sleep and not self._sleeping.isActive():
            self._sleeping.start()
        playing, fraction = self.player.is_playing, self.player.fraction
        self._ticker.setInterval(self._next_look(playing))
        playing = playing or (self._target is not None and self._start_when_ready)     # about to
        self._sync_remotes(playing, fraction)
        self._lively = playing
        if not self.isVisible() or self.isMinimized():
            return
        if playing and not self._film.isActive():
            self._wake_scene()
        speed = self.params.speed
        self.play_btn.set_playing(playing)
        if self._target is not None:
            return                                   # these are still those of the song before
        self.wave.set_fraction(fraction)
        self.ring.set_fraction(fraction)
        self.words.set_seconds(self.player.position_seconds)
        self._another_picture(playing)
        self.pos_label.setText(fmt_time(self.player.position_seconds / speed))
        self.dur_label.setText(fmt_time(self.player.source_seconds / speed))

    def _next_look(self, playing: bool) -> int:
        """Milliseconds until the next look at the player: only as often as the needle moves a pixel.
        The processor is for the song."""
        if not playing:
            return 250
        left = (self.player.source_seconds - self.player.position_seconds) / self.params.speed
        if left < 1:                                  # the next song follows without a gap
            return 33
        if not self.isVisible() or self.isMinimized():
            return 250
        seconds = self.player.source_seconds / self.params.speed
        most = 100 if self.reading and self._words.timed else 250
        return min(most, max(33, round(1000 * seconds / self.ring.steps())))

    def _after_song(self) -> bool:
        """The song is over: what plays now. False: nothing, stay stopped."""
        if self._sleep == "song":
            self._set_sleep(0)
            return False
        following = self._following()
        if settings.get("play/repeat") == "one" or following == self._index:
            self._start_playing()                     # the same song again, moments included
            return True
        if following is None:
            return False
        self._play_at(following, skip=1)              # next one, same sound
        return True

    # --- floating player, tray, window -----------------------------------------------------
    def _build_sound_menu(self) -> QtWidgets.QMenu:
        menu = soft_menu(QtWidgets.QMenu("Sound", self))
        group = QtGui.QActionGroup(menu)
        group.setExclusionPolicy(QtGui.QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self._sound_actions = {}
        self._sound_group = group
        for name in self.preset_buttons:
            self._add_sound_action(menu, name)
        self._sync_sound_menu()
        return menu

    def _add_sound_action(self, menu: QtWidgets.QMenu, name: str) -> None:
        a = self._sound_actions[name] = menu.addAction(name.replace("&", "&&"), lambda: self._apply_preset(name))
        a.setCheckable(True)
        self._sound_group.addAction(a)

    def _sync_sound_menu(self) -> None:
        for name, a in self._sound_actions.items():
            a.setChecked(self.preset_buttons[name].isChecked())

    def _sound_name(self) -> str:
        return next((n for n, b in self.preset_buttons.items() if b.isChecked()), "My sound")

    def _sync_remotes(self, playing: bool, fraction: float) -> None:
        many = len(self._queue) > 1
        if self.tray is not None:
            state = (self._shown, playing, self._following() is not None, many)
            if state != getattr(self, "_tray_state", None):
                self._tray_state = state
                self.tray.set_song(*state)
        self.media_controls.show(
            playing, self.player.source_seconds / self.params.speed, self._following() is not None, many,
            self.volume_btn.slider.value() / 100, settings.get("play/shuffle"), settings.get("play/repeat"))
        if self.mini.isVisible():
            m = self.mini
            if m.title.text() != (label := f"{self._shown} · {self._artist}" if self._artist else self._shown):
                m.title.setText(label)
            m.play_btn.set_playing(playing)
            m.line.set_fraction(fraction)
            m.sound.setText(self._sound_name())
            m.time.setText(fmt_time(self.player.position_seconds / self.params.speed))
            m.prev_btn.setVisible(many)
            m.next_btn.setVisible(many)
            m.next_btn.setEnabled(self._following() is not None)

    def _show_mini(self) -> None:
        """Swap the big window for the floating player."""
        if self._audio is None:
            return
        self.mini.show()
        self.mini.raise_()
        self._tick()
        if self.tray is not None:
            self.hide()
        else:
            self.showMinimized()

    def showMinimized(self) -> None:  # noqa: N802
        self._tucked = True                           # Wayland doesn't tell, not even when asked
        super().showMinimized()

    def bring_forward(self) -> None:
        self._quit_after_save = False                 # wanted again after all
        self._session_end = float("-inf")
        self.mini.hide()
        if self._tucked and QtGui.QGuiApplication.platformName() == "wayland":
            self.hide()                               # no window may undo that there, but a new one can open
        self._tucked = False
        self.setWindowState(self.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self._tick()

    def _toggle_window(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.bring_forward()

    def _about(self) -> None:
        dlg = AboutDialog(self if self.isVisible() else None)
        self._dress_dialog(dlg)
        run(dlg)

    def keyPressEvent(self, e) -> None:  # noqa: N802
        """Plain keys, once the control that has focus had no use for them."""
        key, K = e.key(), QtCore.Qt.Key
        mods = e.modifiers() & ~QtCore.Qt.KeyboardModifier.KeypadModifier
        focus = self.focusWidget()
        if key in (K.Key_Return, K.Key_Enter) and isinstance(focus, QtWidgets.QAbstractButton):
            focus.click()
            return
        actions = {
            K.Key_Space: self._toggle_play, K.Key_N: self._next, K.Key_P: self._previous,
            K.Key_Left: lambda: self._nudge(-5), K.Key_Right: lambda: self._nudge(5),
            K.Key_Delete: self._remove_moment, K.Key_Escape: self._escape,
            K.Key_F: lambda: self._toggle_favourite(self._path), K.Key_L: self._lyrics_pressed,
        }
        if mods == QtCore.Qt.KeyboardModifier.NoModifier and key in actions:
            if not e.isAutoRepeat() or key in (K.Key_Left, K.Key_Right):
                actions[key]()
            return
        super().keyPressEvent(e)

    def _escape(self) -> None:
        if self.reading and self._moment is None:
            self._read(False)
        if not self.search_box.isHidden():
            self._search()
        self._select_moment(None)
        self.setFocus()

    # --- saving ----------------------------------------------------------------------------
    def _show_save_dir(self) -> None:
        folder = save_dir()
        cloud = " (uploads to OneDrive)" if is_synced(folder) else ""
        # Full path on Windows: "Music" alone can't tell the local folder from OneDrive's.
        shown = str(folder) if WINDOWS else pretty_dir(folder)
        self.where_label.setText(f"Saves to {shown}{cloud}")

    def _choose_save_dir(self) -> None:
        start = save_dir()
        while not start.is_dir() and start.parent != start:
            start = start.parent
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Save songs to", str(start))
        if folder:
            set_save_dir(Path(folder))
            LibraryDialog._cache = None              # the song list may now look in a new place
            self._show_save_dir()

    def saving(self) -> bool:
        return self._exporter is not None

    def _save(self) -> None:
        if self._audio is None or self.saving():
            return
        audio, sr, params, artist = self._audio, self._sr, self.params, self._artist
        path = unique_path(save_dir(), export_name(self._title, params))

        def job(progress, cancelled):
            out = render(audio, sr, params, lambda f: progress(f * 0.9), cancelled)
            if out is None:
                return None
            progress(0.92)
            return path if save_mp3(out, sr, path, path.stem, artist, cancelled) else None

        self.save_label.setText(f"Saving {path.name}…")
        self._saving_name = path.name
        self.cancel_btn.setEnabled(True)
        self.progress.setValue(0)
        self.save_stack.setCurrentIndex(1)
        self._exporter = run_worker(job, self._on_saved, self._on_save_failed,
                                    lambda f: self.progress.setValue(int(f * 1000)))

    def _cancel_save(self) -> None:
        if self._exporter is not None:
            self._exporter.cancel_requested = True
            self.save_label.setText("Cancelling…")
            self.cancel_btn.setEnabled(False)

    def _on_saved(self, path: Path | None) -> None:
        self._exporter = None
        if self._quit_after_save:
            self.shut_down()
            return
        if path is None:           # cancelled
            self.save_stack.setCurrentIndex(0)
            return
        self._saved_path = path
        folder = pretty_dir(path.parent)
        self.done_label.setText(f"Saved {path.name}")
        tip(self.done_label, f"In {folder}")
        self.save_stack.setCurrentIndex(2)

    def _on_save_failed(self, msg: str) -> None:
        self._exporter = None
        self._quit_after_save = False
        self.save_stack.setCurrentIndex(0)
        self.bring_forward()
        say(self, "Couldn't save the song", msg)

    def _show_saved(self) -> None:
        if self._saved_path is None:
            return
        # Ask the file manager to highlight the file; fall back to opening the folder.
        if WINDOWS:
            proc = QtCore.QProcess()
            proc.setProgram("explorer.exe")
            proc.setNativeArguments(f'/select,"{self._saved_path}"')   # Explorer wants exactly this form
            if not proc.startDetached():
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self._saved_path.parent)))
            return
        folder = QtCore.QUrl.fromLocalFile(str(self._saved_path.parent))
        address = bytes(QtCore.QUrl.fromLocalFile(str(self._saved_path)).toEncoded().data()).decode()
        bus = QtCore.QProcess(self)

        def answered(*_args) -> None:
            if bus.error() == QtCore.QProcess.ProcessError.FailedToStart or bus.exitCode():
                QtGui.QDesktopServices.openUrl(folder)
            bus.deleteLater()

        bus.finished.connect(answered)
        bus.errorOccurred.connect(lambda e: answered() if e == QtCore.QProcess.ProcessError.FailedToStart else None)
        bus.start("dbus-send", [
            "--session", "--dest=org.freedesktop.FileManager1", "--print-reply", "--reply-timeout=5000",
            "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
            f"array:string:{address.replace(',', '%2C')}", "string:",       # a comma would split the list
        ])

    # --- drag & drop -----------------------------------------------------------------------
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()
            self.card.set_lit(True)

    def dragLeaveEvent(self, e) -> None:  # noqa: N802
        self.card.set_lit(False)

    def dropEvent(self, e) -> None:  # noqa: N802
        self.card.set_lit(False)
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self._open(u.toLocalFile())
                break

    def closeEvent(self, event) -> None:  # noqa: N802
        """Closing the window keeps the music going from the tray; quitting is in the tray menu.
        Without a tray, or before a song is open, closing quits."""
        if self._closing:
            event.accept()
            return
        event.ignore()
        if time.monotonic() - self._session_end < 30:       # older: the log-off was called off
            self.shut_down()
        elif self.tray is not None and self._audio is not None and settings.get("window/close_to_tray"):
            self.hide()
            self.tray.explain_once()
        else:
            self.quit()

    def session_ends(self, _manager=None) -> None:
        """The computer is shutting down or the user logs off: no questions when closing next."""
        self._session_end = time.monotonic()
        self._remember_place()

    def quit(self) -> None:
        self._quit_after_save = False
        if self.saving() and not self._closing:
            self.bring_forward()
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Icon.Question)
            box.setWindowTitle("Still saving")
            box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
            box.setText(f"{self._saving_name} isn't finished yet.")
            finish = box.addButton("Finish, then quit", QtWidgets.QMessageBox.ButtonRole.AcceptRole)
            drop = box.addButton("Quit without saving", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
            box.addButton(QtWidgets.QMessageBox.StandardButton.Cancel)
            box.setDefaultButton(finish)
            title_bar_dark(box, not C["light"])
            run(box)
            if box.clickedButton() is finish and self.saving():
                self._quit_after_save = True
                self._stop()
                self.hide()
                return
            if box.clickedButton() not in (finish, drop):
                return
        self.shut_down()

    def shut_down(self) -> None:
        if self._closing:
            return
        self._remember_place()
        self._closing = True
        self._ticker.stop()
        self._film.stop()
        self._sleeping.stop()
        self.updates.closing(self.player.is_playing)
        self.updates.stop()
        if self._exporter is not None:
            self._exporter.cancel_requested = True
            self._exporter.wait(5000)
        if self._remember.isActive():
            set_last_sound(self.params)
        if self._remember_volume.isActive():
            self._store_volume()
        if not self.isMaximized():
            settings.put("window/size", f"{self.width()}x{self.height()}")
        self.mini.remember_place()
        self.mini.close()
        self.media_keys.stop()
        self.media_controls.stop()
        if self.tray is not None:
            self.tray.icon.hide()
        self.player.close()
        self.close()
        self.quitting.emit()

