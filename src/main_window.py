"""Slowverb's one screen.

SCREEN CONTRACT
- USER: someone at their computer with headphones on, wanting a slowed + reverb version of a
  song they already have.
- JOB: pick a song, find the sound by ear, save it.
- SEE FIRST: the song card — its title and the big play button (before a song is picked: the
  "Choose a song" button).
- GLANCE: the sound presets, and the three core sliders (Speed, Reverb, Bass).
- ON TAP: "+ Add effect" drops an effect on part of the song (a "moment"); its timing editor
  only appears while one is selected. "More" — pitch, keep-original-pitch, whole-song
  Underwater / Telephone / 8D. The song list.
- OFF SCREEN: sample rates, buffer sizes, limiter and engine details.
- PRIMARY ACTION: "Save song" (the only filled button once a song is loaded). Under it, a quiet
  "Saves to <folder> · Change" line; the folder is local by default, never OneDrive.
"""

from __future__ import annotations

import os
import re
import traceback
from dataclasses import replace
from pathlib import Path

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from .audio_io import (
    AUDIO_EXTS, WINDOWS, Song, export_name, folder_songs, is_synced, load_audio, pretty_dir, render,
    save_mp3, scan_library, search_dirs, unique_path,
)
from .dsp import DEFAULT_FADE, EFFECTS, PRESETS, Moment, Params
from .player import Player
from .settings import (
    last_folder, last_sound, save_dir, set_last_folder, set_last_sound, set_save_dir, set_theme_name,
    theme_name,
)
from .widgets import (
    C, FlowLayout, MomentLane, PlayButton, SkipButton, SliderRow, TimeEdit, Toggle,
    Waveform, current_style, set_role, set_theme,
)

NEW_MOMENT_SECONDS = 15.0      # heard length of a freshly added moment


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
            result = self._fn(self.progress.emit, lambda: self.cancel_requested)
        except Exception as exc:  # noqa: BLE001
            traceback.print_exc()
            self.failed.emit(str(exc) or exc.__class__.__name__)
        else:
            self.finished_ok.emit(result)


def fmt_time(seconds: float) -> str:
    s = int(max(0, seconds))
    return f"{s // 60}:{s % 60:02d}"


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
        self.message = set_role(QtWidgets.QLabel("Looking for music…"), "role", "muted")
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

        if LibraryDialog._cache is not None:
            self._show(LibraryDialog._cache)
        self._dirs = search_dirs(save_dir())
        self._worker = Worker(lambda progress, cancelled: scan_library(self._dirs))
        self._worker.finished_ok.connect(self._on_scanned)
        self._worker.start()

    def _on_scanned(self, songs: list[Song]) -> None:
        LibraryDialog._cache = songs
        self._show(songs)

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
            item.setToolTip(s.path)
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
    """A sidebar row: track number (or a play mark on the song playing) and the song name."""

    def paint(self, painter, option, index) -> None:
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        title, playing = opt.text, bool(index.data(PLAYING_ROLE))
        opt.text = ""
        opt.widget.style().drawControl(QtWidgets.QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        r = opt.rect.adjusted(10, 0, -10, 0)
        painter.save()
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        if playing:
            painter.setPen(QtCore.Qt.PenStyle.NoPen)
            painter.setBrush(QtGui.QColor(C["accent"]))
            cy = r.center().y()
            painter.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(r.left() + 4, cy - 5),
                                                 QtCore.QPointF(r.left() + 4, cy + 5),
                                                 QtCore.QPointF(r.left() + 12, cy)]))
        else:
            painter.setPen(QtGui.QColor(C["muted"]))
            painter.drawText(QtCore.QRect(r.left(), r.top(), 24, r.height()),
                             QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                             str(index.row() + 1))
        f = QtGui.QFont(opt.font)
        f.setBold(playing)
        painter.setFont(f)
        painter.setPen(QtGui.QColor(C["accent"] if playing else C["text"]))
        tr = r.adjusted(30, 0, 0, 0)
        painter.drawText(tr, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter,
                         QtGui.QFontMetrics(f).elidedText(title, QtCore.Qt.TextElideMode.ElideRight, tr.width()))
        painter.restore()

    def sizeHint(self, option, index):
        return QtCore.QSize(180, QtGui.QFontMetrics(option.font).height() + 18)


PLAYING_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2


# --- main window ---------------------------------------------------------------------------
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, open_path: str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Slowverb")
        self.setStyleSheet(set_theme(self._effective_theme()))
        self.setAcceptDrops(True)
        self.resize(900, 800)
        self.setMinimumWidth(460)

        self.player = Player()
        # The sound carries on from song to song and from one run to the next: whatever you last
        # set is what the next song plays with.
        self.params = last_sound()
        self._remember = QtCore.QTimer(self, singleShot=True, interval=400)
        self._remember.timeout.connect(lambda: set_last_sound(self.params))
        # Playing a folder: the songs in order, which one is playing, and the next one decoded
        # ahead of time so it starts without a gap.
        self._queue: list[str] = []
        self._queue_folder = ""
        self._index = -1
        self._prefetch: Worker | None = None
        self._prefetched: tuple | None = None
        self._waiting_for: str | None = None
        self._listed: tuple | None = None
        self._audio: np.ndarray | None = None
        self._sr = 44100
        self._title = ""
        self._loader: Worker | None = None
        self._exporter: Worker | None = None

        self._build()
        self._sync_controls()
        self._set_song_state("empty")

        self._ticker = QtCore.QTimer(self)
        self._ticker.setInterval(33)
        self._ticker.timeout.connect(self._tick)
        self._ticker.start()

        for keys, fn in (
            ("Space", self._toggle_play),
            ("Ctrl+O", self._choose_song),
            ("Ctrl+Shift+O", self._choose_folder),
            ("N", self._next),
            ("P", self._previous),
            ("Ctrl+S", self._save),
            ("Left", lambda: self._nudge(-5)),
            ("Right", lambda: self._nudge(5)),
            ("Delete", self._remove_moment),
            ("Escape", lambda: self._select_moment(None)),
        ):
            QtGui.QShortcut(QtGui.QKeySequence(keys), self, fn)

        if open_path:
            QtCore.QTimer.singleShot(0, lambda: self._open(open_path))

    # --- layout ----------------------------------------------------------------------------
    def _build(self) -> None:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QtWidgets.QWidget(objectName="page")
        scroll.setWidget(page)
        central = QtWidgets.QWidget(objectName="page")
        split = QtWidgets.QHBoxLayout(central)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)
        split.addWidget(self._build_sidebar())
        split.addWidget(scroll, 1)
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(page)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(0)
        root.addStretch(0)            # grows only before a song is picked, to centre the card
        self._root = root

        # Song card
        card = QtWidgets.QFrame(objectName="card")
        cl = QtWidgets.QVBoxLayout(card)
        cl.setContentsMargins(22, 20, 22, 20)
        cl.setSpacing(6)
        self.song_stack = QtWidgets.QStackedWidget()
        cl.addWidget(self.song_stack)

        # - empty state
        empty = QtWidgets.QWidget()
        el = QtWidgets.QVBoxLayout(empty)
        el.setContentsMargins(0, 18, 0, 18)
        el.setSpacing(10)
        t = set_role(QtWidgets.QLabel("Pick a song to slow down"), "role", "title")
        t.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        hint = set_role(QtWidgets.QLabel("From your Music folder, or drop a song or a folder here."), "role", "muted")
        hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_error = set_role(QtWidgets.QLabel(), "role", "error")
        self.empty_error.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.empty_error.setWordWrap(True)
        self.empty_error.hide()
        choose = set_role(QtWidgets.QPushButton("Choose a song"), "kind", "primary")
        choose.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        choose.clicked.connect(self._choose_song)
        choose.setMinimumWidth(220)
        el.addWidget(t)
        el.addWidget(hint)
        el.addSpacing(8)
        el.addWidget(choose, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        play_folder = set_role(QtWidgets.QPushButton("or play a whole folder"), "kind", "link")
        play_folder.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        play_folder.clicked.connect(self._choose_folder)
        el.addWidget(play_folder, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
        el.addWidget(self.empty_error)
        self.song_stack.addWidget(empty)

        # - loaded state
        loaded = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(loaded)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.setSpacing(4)
        top = QtWidgets.QHBoxLayout()
        self.title_label = set_role(QtWidgets.QLabel(), "role", "title")
        self.title_label.setWordWrap(True)
        change = set_role(QtWidgets.QPushButton("Change song"), "kind", "link")
        change.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        change.clicked.connect(self._choose_song)
        top.addWidget(self.title_label, 1)
        top.addWidget(change, 0, QtCore.Qt.AlignmentFlag.AlignTop)
        ll.addLayout(top)
        self.subtitle = set_role(QtWidgets.QLabel(), "role", "muted")
        ll.addWidget(self.subtitle)
        ll.addSpacing(14)
        self.wave = Waveform()
        self.wave.seek.connect(self.player.seek)
        ll.addWidget(self.wave)
        ll.addSpacing(6)
        self.lane = MomentLane()
        self.lane.colors = {k: e.color for k, e in EFFECTS.items()}
        self.lane.labels = {k: e.label for k, e in EFFECTS.items()}
        self.lane.changed.connect(self._set_moments)
        self.lane.selected.connect(self._select_moment)
        ll.addWidget(self.lane)
        times = QtWidgets.QHBoxLayout()
        self.pos_label = set_role(QtWidgets.QLabel("0:00"), "role", "muted")
        self.dur_label = set_role(QtWidgets.QLabel("0:00"), "role", "muted")
        times.addWidget(self.pos_label)
        times.addStretch(1)
        times.addWidget(self.dur_label)
        ll.addLayout(times)
        transport = QtWidgets.QGridLayout()
        transport.setColumnStretch(0, 1)
        transport.setColumnStretch(2, 1)
        self.add_btn = set_role(QtWidgets.QPushButton("+ Add effect"), "kind", "chip")
        self.add_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.add_btn.setToolTip("Put an effect on the song from where it's playing now")
        add_menu = QtWidgets.QMenu(self.add_btn)
        for key, eff in EFFECTS.items():
            add_menu.addAction(eff.label, lambda k=key: self._add_moment(k))
        self.add_btn.setMenu(add_menu)
        self.add_btn.setStyleSheet("QPushButton::menu-indicator { width: 0; }")
        transport.addWidget(self.add_btn, 0, 0, QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter)
        self.play_btn = PlayButton()
        self.play_btn.clicked.connect(self._toggle_play)
        center = QtWidgets.QHBoxLayout()
        center.setSpacing(14)
        self.prev_btn = SkipButton(forward=False)
        self.prev_btn.clicked.connect(self._previous)
        self.next_btn = SkipButton(forward=True)
        self.next_btn.clicked.connect(self._next)
        center.addWidget(self.prev_btn)
        center.addWidget(self.play_btn)
        center.addWidget(self.next_btn)
        transport.addLayout(center, 0, 1)
        ll.addLayout(transport)
        ll.addWidget(self._build_moment_editor())
        self.song_stack.addWidget(loaded)

        # - loading state
        loading = QtWidgets.QWidget()
        ld = QtWidgets.QVBoxLayout(loading)
        ld.setContentsMargins(0, 40, 0, 40)
        self.loading_label = set_role(QtWidgets.QLabel("Opening…"), "role", "muted")
        self.loading_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        ld.addWidget(self.loading_label)
        self.song_stack.addWidget(loading)
        self._pages = {"empty": empty, "loaded": loaded, "loading": loading}

        root.addWidget(card)
        root.addSpacing(28)

        # Controls (dimmed until a song is loaded)
        self.controls = QtWidgets.QWidget()
        ctl = QtWidgets.QVBoxLayout(self.controls)
        ctl.setContentsMargins(4, 0, 4, 0)
        ctl.setSpacing(10)

        ctl.addWidget(set_role(QtWidgets.QLabel("SOUND"), "role", "section"))
        chips = QtWidgets.QWidget()
        flow = FlowLayout(chips)
        self.preset_buttons: dict[str, QtWidgets.QPushButton] = {}
        for name in ["Original", *PRESETS]:
            b = set_role(QtWidgets.QPushButton(name), "kind", "chip")
            b.setCheckable(True)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, n=name: self._apply_preset(n))
            flow.addWidget(b)
            self.preset_buttons[name] = b
        ctl.addWidget(chips)
        ctl.addSpacing(12)

        self.speed = SliderRow("Speed", 0.5, 2.0, 0.01, lambda v: f"{v:.2f}×")
        self.speed.changed.connect(lambda v: self._set(speed=round(v, 2)))
        self.reverb = SliderRow("Reverb", 0.0, 1.0, 0.01, lambda v: f"{v * 100:.0f}%")
        self.reverb.changed.connect(lambda v: self._set(reverb=round(v, 2)))
        self.bass = SliderRow("Bass", 0.0, 1.0, 0.01, lambda v: f"+{v * 15:.1f} dB" if v else "Off")
        self.bass.changed.connect(lambda v: self._set(bass=round(v, 2)))
        for row in (self.speed, self.reverb, self.bass):
            ctl.addWidget(row)

        # More (on tap)
        self.more_btn = QtWidgets.QToolButton()
        self.more_btn.setText("More: pitch and effects")
        self.more_btn.setCheckable(True)
        self.more_btn.setArrowType(QtCore.Qt.ArrowType.RightArrow)
        self.more_btn.setToolButtonStyle(QtCore.Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.more_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.more_btn.toggled.connect(self._toggle_more)
        ctl.addSpacing(4)
        ctl.addWidget(self.more_btn)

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
        self.pitch = SliderRow("Pitch", -12, 12, 1, lambda v: f"{v:+.0f} st" if v else "0")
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

        root.addWidget(self.controls)
        root.addStretch(1)
        root.addSpacing(24)

        # Save
        self.save_stack = QtWidgets.QStackedWidget()
        idle = QtWidgets.QWidget()
        il = QtWidgets.QVBoxLayout(idle)
        il.setContentsMargins(0, 0, 0, 0)
        il.setSpacing(6)
        self.save_btn = set_role(QtWidgets.QPushButton("Save song"), "kind", "primary")
        self.save_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self._save)
        il.addWidget(self.save_btn)
        where = QtWidgets.QHBoxLayout()
        where.setSpacing(8)
        where.addStretch(1)
        self.where_label = set_role(QtWidgets.QLabel(), "role", "muted")
        where.addWidget(self.where_label)
        change_dir = set_role(QtWidgets.QPushButton("Change"), "kind", "link")
        change_dir.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        change_dir.clicked.connect(self._choose_save_dir)
        where.addWidget(change_dir)
        where.addStretch(1)
        il.addLayout(where)
        self.save_stack.addWidget(idle)
        self._show_save_dir()

        running = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(running)
        rl.setContentsMargins(0, 4, 0, 4)
        rrow = QtWidgets.QHBoxLayout()
        self.save_label = QtWidgets.QLabel("Saving…")
        cancel = set_role(QtWidgets.QPushButton("Cancel"), "kind", "link")
        cancel.clicked.connect(self._cancel_save)
        rrow.addWidget(self.save_label, 1)
        rrow.addWidget(cancel)
        rl.addLayout(rrow)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        rl.addWidget(self.progress)
        self.save_stack.addWidget(running)

        done = QtWidgets.QWidget()
        dl = QtWidgets.QVBoxLayout(done)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.setSpacing(2)
        self.done_label = QtWidgets.QLabel()
        self.done_label.setWordWrap(True)
        self.done_label.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        dl.addWidget(self.done_label)
        drow = QtWidgets.QHBoxLayout()
        drow.setSpacing(16)
        for text, fn in (("Show in folder", self._show_saved), ("Save again", self._save)):
            b = set_role(QtWidgets.QPushButton(text), "kind", "link")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            drow.addWidget(b)
        drow.addStretch(1)
        dl.addLayout(drow)
        self.save_stack.addWidget(done)
        self._saved_path: Path | None = None
        root.addWidget(self.save_stack)

    def _build_sidebar(self) -> QtWidgets.QWidget:
        """The album you're in: every song, the one playing marked. Click one to play it."""
        self.sidebar = QtWidgets.QFrame(objectName="sidebar")
        self.sidebar.setFixedWidth(260)
        lay = QtWidgets.QVBoxLayout(self.sidebar)
        lay.setContentsMargins(14, 22, 10, 14)
        lay.setSpacing(2)
        self.album_label = set_role(QtWidgets.QLabel(), "role", "album")
        self.album_label.setContentsMargins(10, 0, 0, 0)
        self.count_label = set_role(QtWidgets.QLabel(), "role", "muted")
        self.count_label.setContentsMargins(10, 0, 0, 0)
        lay.addWidget(self.album_label)
        lay.addWidget(self.count_label)
        lay.addSpacing(12)
        self.tracks = QtWidgets.QListWidget(objectName="tracks")
        self.tracks.setItemDelegate(TrackDelegate(self.tracks))
        self.tracks.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tracks.itemClicked.connect(lambda item: self._pick_track(self.tracks.row(item)))
        self.tracks.itemActivated.connect(lambda item: self._pick_track(self.tracks.row(item)))
        lay.addWidget(self.tracks, 1)
        foot = QtWidgets.QHBoxLayout()
        for text, fn in (("Open folder", self._choose_folder), ("", self._toggle_theme)):
            b = set_role(QtWidgets.QPushButton(text), "kind", "link")
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(fn)
            foot.addWidget(b)
            if not text:
                self.theme_btn = b
            else:
                foot.addStretch(1)
        lay.addLayout(foot)
        self._label_theme_button()
        self.sidebar.hide()
        return self.sidebar

    def _pick_track(self, row: int) -> None:
        if row != self._index:
            self._play_at(row)

    # --- light / dark ----------------------------------------------------------------------
    def _effective_theme(self) -> str:
        """The saved choice, or Windows' own light/dark setting until one is made."""
        name = theme_name()
        if name in ("light", "dark"):
            return name
        scheme = QtGui.QGuiApplication.styleHints().colorScheme()
        return "light" if scheme == QtCore.Qt.ColorScheme.Light else "dark"

    def _toggle_theme(self) -> None:
        name = "dark" if self._effective_theme() == "light" else "light"
        set_theme_name(name)
        self._apply_theme(name)

    def _apply_theme(self, name: str) -> None:
        self.setStyleSheet(set_theme(name))
        _title_bar_dark(self, name == "dark")
        self._label_theme_button()
        for w in self.findChildren(QtWidgets.QWidget):
            w.update()                                # hand-drawn parts read the new colours

    def _label_theme_button(self) -> None:
        if hasattr(self, "theme_btn"):
            self.theme_btn.setText("Dark mode" if self._effective_theme() == "light" else "Light mode")

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        _title_bar_dark(self, self._effective_theme() == "dark")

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
        self.ed_fade.setButtonSymbols(QtWidgets.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.ed_fade.setFixedWidth(64)
        self.ed_fade.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.ed_fade.setToolTip("How long the effect takes to fade in and out")
        self.ed_fade.valueChanged.connect(lambda v: self._edit_moment(fade=v * self.params.speed))
        row.addWidget(self.ed_fade)
        lay.addLayout(row)
        self.editor = box
        self._moment: int | None = None
        box.hide()
        return box

    def _toggle_more(self, on: bool) -> None:
        self.more.setVisible(on)
        self.more_btn.setArrowType(QtCore.Qt.ArrowType.DownArrow if on else QtCore.Qt.ArrowType.RightArrow)

    # --- song state ------------------------------------------------------------------------
    def _set_song_state(self, state: str) -> None:
        self.song_stack.setCurrentWidget(self._pages[state])
        has_song = state == "loaded" or self._audio is not None
        self.controls.setVisible(has_song)       # first launch: one clear starting action
        self._root.setStretch(0, 0 if has_song else 1)
        self.sidebar.setVisible(bool(self._queue) and has_song)
        self.save_stack.setVisible(has_song)
        if self.save_stack.currentIndex() == 0:
            self.save_btn.setEnabled(has_song)

    def _choose_song(self) -> None:
        dlg = LibraryDialog(self)
        dlg.setStyleSheet(current_style())
        if dlg.exec() and dlg.chosen:
            self._open(dlg.chosen)

    def _choose_folder(self) -> None:
        folder = ask_folder(self)
        if folder:
            self._open(folder)

    def _open(self, path: str) -> None:
        """A song on its own, or a folder to play from the top."""
        if os.path.isdir(path):
            songs = folder_songs(path)
            if not songs:
                QtWidgets.QMessageBox.information(
                    self, "No songs here", f"There are no audio files in {pretty_dir(path)}.")
                return
            set_last_folder(path)
            self._set_queue(songs, path)
        else:
            # A single song: its album (the songs in its folder) goes in the sidebar.
            folder = os.path.dirname(path)
            songs = folder_songs(folder, recursive=False)
            norm = [os.path.normcase(os.path.abspath(x)) for x in songs]
            key = os.path.normcase(os.path.abspath(path))
            if key not in norm:
                songs, norm = [path], [key]
            self._set_queue(songs, folder)
            self._play_at(norm.index(key))
            return
        self._play_at(0)

    def _set_queue(self, songs: list[str], folder: str) -> None:
        self._queue, self._queue_folder, self._index = songs, folder, -1
        self._prefetched = None
        self._waiting_for = None

    def _play_at(self, index: int, auto: bool = False) -> None:
        if not 0 <= index < len(self._queue):
            return
        if self._loader is not None and self._loader.isRunning():
            return
        self._index = index
        self._waiting_for = None
        path = self._queue[index]
        self.player.pause()
        prev_state = "loaded" if self._audio is not None else "empty"
        if self._prefetched is not None and self._prefetched[0] == path:
            result, self._prefetched = self._prefetched, None
            self._on_loaded(result)
            return
        self.loading_label.setText(f"Opening {os.path.basename(path)}…")
        self._set_song_state("loading")
        if self._prefetch is not None and self._prefetch.isRunning() and self._prefetch.path == path:
            self._waiting_for = path                 # already being decoded: just wait for it
            return
        self._loader = Worker(lambda progress, cancelled: (path, *load_audio(path), _read_tags(path)))
        self._loader.finished_ok.connect(self._on_loaded)
        self._loader.failed.connect(lambda msg: self._on_load_failed(path, msg, prev_state, auto))
        self._loader.start()

    def _prefetch_next(self) -> None:
        nxt = self._index + 1
        if nxt >= len(self._queue) or (self._prefetch is not None and self._prefetch.isRunning()):
            return
        path = self._queue[nxt]
        worker = Worker(lambda progress, cancelled: (path, *load_audio(path), _read_tags(path)))
        worker.path = path

        def done(result) -> None:
            if self._waiting_for == path:
                self._waiting_for = None
                self._on_loaded(result)
            elif path in self._queue:
                self._prefetched = result

        def failed(msg: str) -> None:
            if self._waiting_for == path:
                self._waiting_for = None
                self._on_load_failed(path, msg, "loaded", True)

        worker.finished_ok.connect(done)
        worker.failed.connect(failed)
        self._prefetch = worker
        worker.start()

    def _loading(self) -> bool:
        return self._waiting_for is not None or (self._loader is not None and self._loader.isRunning())

    def _next(self) -> None:
        self._play_at(self._index + 1)

    def _previous(self) -> None:
        # Like any music player: a few seconds in, "previous" goes back to the start of the song.
        if self._audio is not None and (self.player.position_seconds / self.params.speed > 3 or self._index <= 0):
            self.player.seek(0)
            return
        self._play_at(self._index - 1)

    def _sync_queue(self) -> None:
        many = len(self._queue) > 1
        self.prev_btn.setVisible(many)
        self.next_btn.setVisible(many)
        self.next_btn.setEnabled(self._index + 1 < len(self._queue))
        # Sidebar: rebuild the list only when the album changed; otherwise just move the mark.
        if self._listed != (self._queue_folder, len(self._queue)):
            self._listed = (self._queue_folder, len(self._queue))
            self.tracks.clear()
            for path in self._queue:
                # "03 - Song" shows as "Song": the row already has its number.
                name = re.sub(r"^\s*\d{1,3}\s*[-._)]?\s+", "", Path(path).stem) or Path(path).stem
                item = QtWidgets.QListWidgetItem(name)
                item.setToolTip(path)
                self.tracks.addItem(item)
            name = os.path.basename(self._queue_folder.rstrip("\\/")) or self._queue_folder
            self.album_label.setText(name)
            self.album_label.setToolTip(self._queue_folder)
            self.count_label.setText(f"{len(self._queue)} song{'s' if len(self._queue) != 1 else ''}")
        for i in range(self.tracks.count()):
            self.tracks.item(i).setData(PLAYING_ROLE, i == self._index)
        if 0 <= self._index < self.tracks.count():
            self.tracks.setCurrentRow(self._index)
            self.tracks.scrollToItem(self.tracks.item(self._index))

    def _on_loaded(self, result) -> None:
        path, audio, sr, (title, artist) = result
        self._audio, self._sr = audio, sr
        self._title = title
        self.title_label.setText(title)
        self.subtitle.setText(artist or os.path.basename(path))
        self.subtitle.setToolTip(path)
        self._moment = None
        self.params = replace(self.params, moments=())     # moments belong to a song; the sound carries on
        self.player.set_params(self.params)
        self.player.load(audio, sr)
        self.wave.set_audio(audio)
        self._sync_controls()
        self.save_stack.setCurrentIndex(0)
        self.empty_error.hide()
        self._set_song_state("loaded")
        self._sync_queue()
        self._tick()
        self.player.play()
        self._prefetch_next()

    def _on_load_failed(self, path: str, msg: str, prev_state: str, auto: bool = False) -> None:
        if auto and self._index + 1 < len(self._queue):
            self._set_song_state(prev_state)
            self._play_at(self._index + 1, auto=True)       # unreadable file in an album: skip it
            return
        self._set_song_state(prev_state)
        text = f"Couldn't open {os.path.basename(path)}. It may not be an audio file.\n({msg})"
        if prev_state == "empty":
            self.empty_error.setText(text)
            self.empty_error.show()
        else:
            QtWidgets.QMessageBox.warning(self, "Couldn't open that file", text)

    # --- params ----------------------------------------------------------------------------
    def _set(self, **changes) -> None:
        self.params = replace(self.params, **changes)
        self.player.set_params(self.params)
        self._sync_controls()
        self._remember.start()

    def _apply_preset(self, name: str) -> None:
        base = Params() if name == "Original" else PRESETS[name]
        self.params = replace(base, keep_pitch=self.params.keep_pitch, moments=self.params.moments)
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
            b.setChecked(p.same_sound(Params() if name == "Original" else PRESETS[name]))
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
        self.wave.set_bands([(m.start / total, m.end / total, EFFECTS[m.effect].color) for m in moments])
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
        self.player.play()

    # --- transport -------------------------------------------------------------------------
    def _toggle_play(self) -> None:
        if self._audio is not None:
            self.player.toggle()
            self._tick()

    def _nudge(self, seconds: float) -> None:
        if self._audio is None:
            return
        total = self.player.source_seconds
        src = self.player.position_seconds + seconds * self.params.speed
        self.player.seek(src / total if total else 0)

    def _tick(self) -> None:
        if self._audio is None:
            return
        if self.player.ended and self._index + 1 < len(self._queue) and not self._loading():
            self._play_at(self._index + 1, auto=True)       # song over: next one, same sound
            return
        speed = self.params.speed
        self.play_btn.set_playing(self.player.is_playing)
        self.wave.set_fraction(self.player.fraction)
        self.pos_label.setText(fmt_time(self.player.position_seconds / speed))
        self.dur_label.setText(fmt_time(self.player.source_seconds / speed))

    # --- saving ----------------------------------------------------------------------------
    def _show_save_dir(self) -> None:
        folder = save_dir()
        cloud = " (uploads to OneDrive)" if is_synced(folder) else ""
        # Full path on Windows: "Music" alone can't tell the local folder from OneDrive's.
        shown = str(folder) if WINDOWS else pretty_dir(folder)
        self.where_label.setText(f"Saves to {shown}{cloud}")
        self.where_label.setToolTip(str(folder))

    def _choose_save_dir(self) -> None:
        start = save_dir()
        while not start.is_dir() and start.parent != start:
            start = start.parent
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Save songs to", str(start))
        if folder:
            set_save_dir(Path(folder))
            LibraryDialog._cache = None              # the song list may now look in a new place
            self._show_save_dir()

    def _save(self) -> None:
        if self._audio is None or (self._exporter is not None and self._exporter.isRunning()):
            return
        audio, sr, params = self._audio, self._sr, self.params
        path = unique_path(save_dir(), export_name(self._title, params))

        def job(progress, cancelled):
            out = render(audio, sr, params, lambda f: progress(f * 0.9), cancelled)
            if out is None:
                return None
            progress(0.92)
            save_mp3(out, sr, path)
            return path

        self.save_label.setText(f"Saving {path.name}…")
        self.progress.setValue(0)
        self.save_stack.setCurrentIndex(1)
        self._exporter = Worker(job)
        self._exporter.progress.connect(lambda f: self.progress.setValue(int(f * 1000)))
        self._exporter.finished_ok.connect(self._on_saved)
        self._exporter.failed.connect(self._on_save_failed)
        self._exporter.start()

    def _cancel_save(self) -> None:
        if self._exporter is not None:
            self._exporter.cancel_requested = True
        self.save_stack.setCurrentIndex(0)

    def _on_saved(self, path: Path | None) -> None:
        if path is None:           # cancelled
            self.save_stack.setCurrentIndex(0)
            return
        self._saved_path = path
        folder = pretty_dir(path.parent)
        self.done_label.setText(f"Saved to {folder}\n{path.name}")
        self.save_stack.setCurrentIndex(2)

    def _on_save_failed(self, msg: str) -> None:
        self.save_stack.setCurrentIndex(0)
        QtWidgets.QMessageBox.warning(self, "Couldn't save", f"Saving failed: {msg}")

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
        bus = QtCore.QProcess()
        ok = bus.startDetached("dbus-send", [
            "--session", "--dest=org.freedesktop.FileManager1", "--type=method_call",
            "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems",
            f"array:string:{QtCore.QUrl.fromLocalFile(str(self._saved_path)).toString()}", "string:",
        ])
        if not ok:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(self._saved_path.parent)))

    # --- drag & drop -----------------------------------------------------------------------
    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if any(u.isLocalFile() for u in e.mimeData().urls()):
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        for u in e.mimeData().urls():
            if u.isLocalFile():
                self._open(u.toLocalFile())
                break

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._exporter is not None and self._exporter.isRunning():
            self._exporter.cancel_requested = True
            self._exporter.wait(3000)
        if self._remember.isActive():
            set_last_sound(self.params)
        self.player.close()
        super().closeEvent(event)


def _read_tags(path: str) -> tuple[str, str | None]:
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


def _title_bar_dark(window: QtWidgets.QWidget, dark: bool) -> None:
    """Match the Windows title bar to the theme (it follows the system setting otherwise)."""
    if not WINDOWS:
        return
    try:
        import ctypes

        value = ctypes.c_int(1 if dark else 0)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(window.winId())), 20, ctypes.byref(value), ctypes.sizeof(value))
    except (OSError, AttributeError):
        pass
