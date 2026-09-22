"""The Qt UI: file bar, waveform, presets, effect sliders, transport, export."""

from __future__ import annotations

import os

import numpy as np
from PySide6 import QtCore, QtWidgets

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
import pyqtgraph as pg  # noqa: E402  (must be imported after the Qt binding)

from .player import Player  # noqa: E402
from .processing import PRESETS, Params, export_audio, load_audio, process  # noqa: E402

WAVE_BUCKETS = 2000


class RenderThread(QtCore.QThread):
    """Runs the (possibly slow) effect chain off the UI thread."""

    done = QtCore.Signal(object)  # emits processed audio (channels, samples)

    def __init__(self, source: np.ndarray, samplerate: int, params: Params) -> None:
        super().__init__()
        self._source = source
        self._sr = samplerate
        self._params = params

    def run(self) -> None:  # noqa: D401
        self.done.emit(process(self._source, self._sr, self._params))


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Slowed + Reverb + Bass Boost — free edition")
        self.resize(920, 620)

        self.player = Player()
        self._source: np.ndarray | None = None   # original audio (channels, samples)
        self._processed: np.ndarray | None = None
        self._sr = 44100
        self._filename = ""

        self._rendering = False
        self._render_again = False
        self._thread: RenderThread | None = None

        self._build_ui()

        # Playhead ticker
        self._ticker = QtCore.QTimer(self)
        self._ticker.setInterval(30)
        self._ticker.timeout.connect(self._update_playhead)
        self._ticker.start()

    # --- UI construction -----------------------------------------------------
    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)

        # File bar
        bar = QtWidgets.QHBoxLayout()
        add_btn = QtWidgets.QPushButton("Add file")
        add_btn.clicked.connect(self._open_file)
        clear_btn = QtWidgets.QPushButton("Clear")
        clear_btn.clicked.connect(self._clear)
        self.export_btn = QtWidgets.QPushButton("Export…")
        self.export_btn.clicked.connect(self._export)
        self.export_btn.setEnabled(False)
        bar.addWidget(add_btn)
        bar.addWidget(clear_btn)
        bar.addStretch(1)
        bar.addWidget(self.export_btn)
        root.addLayout(bar)

        self.title_label = QtWidgets.QLabel("No file loaded")
        self.title_label.setStyleSheet("font-weight: bold;")
        root.addWidget(self.title_label)

        # Waveform
        self.plot = pg.PlotWidget()
        self.plot.setMenuEnabled(False)
        self.plot.hideAxis("left")
        self.plot.hideAxis("bottom")
        self.plot.setYRange(-1.05, 1.05, padding=0)
        self.plot.setMouseEnabled(x=False, y=False)
        self._wave_curve = self.plot.plot([], [], fillLevel=0, brush=(150, 90, 200, 180))
        self._playhead = pg.InfiniteLine(pos=0, angle=90, pen=pg.mkPen((240, 240, 240), width=2))
        self.plot.addItem(self._playhead)
        self.plot.scene().sigMouseClicked.connect(self._seek_from_click)
        root.addWidget(self.plot, stretch=1)

        # Time row
        time_row = QtWidgets.QHBoxLayout()
        self.pos_label = QtWidgets.QLabel("0:00")
        self.dur_label = QtWidgets.QLabel("0:00")
        time_row.addWidget(self.pos_label)
        time_row.addStretch(1)
        time_row.addWidget(self.dur_label)
        root.addLayout(time_row)

        # Presets
        preset_row = QtWidgets.QHBoxLayout()
        preset_row.addWidget(QtWidgets.QLabel("Presets:"))
        for name in PRESETS:
            b = QtWidgets.QPushButton(name)
            b.clicked.connect(lambda _=False, n=name: self._apply_preset(n))
            preset_row.addWidget(b)
        preset_row.addStretch(1)
        root.addLayout(preset_row)

        # Character effects (stackable toggles)
        fx_row = QtWidgets.QHBoxLayout()
        fx_row.addWidget(QtWidgets.QLabel("Effects:"))
        self.fx_underwater = self._add_fx_toggle(fx_row, "Underwater")
        self.fx_telephone = self._add_fx_toggle(fx_row, "Telephone")
        self.fx_8d = self._add_fx_toggle(fx_row, "8D Audio")
        fx_row.addStretch(1)
        root.addLayout(fx_row)

        # Sliders
        grid = QtWidgets.QGridLayout()
        self.speed = self._add_slider(grid, 0, "Speed", 50, 200, 100, self._fmt_speed)
        self.reverb = self._add_slider(grid, 1, "Reverb", 0, 100, 0, lambda v: f"{v}%")
        self.pitch = self._add_slider(grid, 2, "Pitch", -12, 12, 0, lambda v: f"{v:+d} st")
        self.bass = self._add_slider(grid, 3, "Bass boost", 0, 100, 0, lambda v: f"{v}%")
        root.addLayout(grid)

        # Transport
        transport = QtWidgets.QHBoxLayout()
        self.play_btn = QtWidgets.QPushButton("▶  Play")
        self.play_btn.setEnabled(False)
        self.play_btn.clicked.connect(self._toggle_play)
        self.status_label = QtWidgets.QLabel("Load an audio file to begin.")
        transport.addWidget(self.play_btn)
        transport.addWidget(self.status_label)
        transport.addStretch(1)
        root.addLayout(transport)

    def _add_slider(self, grid, row, label, lo, hi, val, fmt):
        name = QtWidgets.QLabel(label)
        slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        slider.setRange(lo, hi)
        slider.setValue(val)
        value = QtWidgets.QLabel(fmt(val))
        value.setMinimumWidth(60)
        slider.valueChanged.connect(lambda v: value.setText(fmt(v)))
        slider.sliderReleased.connect(self._request_render)
        grid.addWidget(name, row, 0)
        grid.addWidget(slider, row, 1)
        grid.addWidget(value, row, 2)
        return slider

    def _add_fx_toggle(self, row, label):
        btn = QtWidgets.QPushButton(label)
        btn.setCheckable(True)
        btn.toggled.connect(self._request_render)
        row.addWidget(btn)
        return btn

    @staticmethod
    def _fmt_speed(v: int) -> str:
        return f"{v / 100:.2f}x"

    # --- actions -------------------------------------------------------------
    def _open_file(self) -> None:
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Open audio", "", "Audio (*.mp3 *.wav *.flac *.ogg *.m4a);;All files (*)"
        )
        if not path:
            return
        try:
            self._source, self._sr = load_audio(path)
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "Could not open file", str(exc))
            return
        self._filename = os.path.basename(path)
        self.title_label.setText(self._filename)
        self.play_btn.setEnabled(True)
        self.export_btn.setEnabled(True)
        self._request_render()

    def _clear(self) -> None:
        self.player.pause()
        self._source = self._processed = None
        self._filename = ""
        self.title_label.setText("No file loaded")
        self._wave_curve.setData([], [])
        for btn in (self.fx_underwater, self.fx_telephone, self.fx_8d):
            btn.blockSignals(True)
            btn.setChecked(False)
            btn.blockSignals(False)
        self.play_btn.setEnabled(False)
        self.export_btn.setEnabled(False)
        self.status_label.setText("Load an audio file to begin.")

    def _apply_preset(self, name: str) -> None:
        p = PRESETS[name]
        self.speed.setValue(int(round(p.speed * 100)))
        self.reverb.setValue(int(round(p.reverb * 100)))
        self.pitch.setValue(int(round(p.pitch)))
        self.bass.setValue(int(round(p.bass / 15.0 * 100)))
        # Sync effect toggles without each one firing its own render.
        for btn, val in (
            (self.fx_underwater, p.underwater),
            (self.fx_telephone, p.telephone),
            (self.fx_8d, p.eightd),
        ):
            btn.blockSignals(True)
            btn.setChecked(val)
            btn.blockSignals(False)
        self._request_render()

    def _current_params(self) -> Params:
        return Params(
            speed=self.speed.value() / 100.0,
            pitch=float(self.pitch.value()),
            reverb=self.reverb.value() / 100.0,
            bass=self.bass.value() / 100.0 * 15.0,
            underwater=self.fx_underwater.isChecked(),
            telephone=self.fx_telephone.isChecked(),
            eightd=self.fx_8d.isChecked(),
        )

    def _toggle_play(self) -> None:
        if self.player.is_playing:
            self.player.pause()
            self.play_btn.setText("▶  Play")
        else:
            self.player.play()
            self.play_btn.setText("⏸  Pause")

    def _export(self) -> None:
        if self._processed is None:
            return
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Export audio", "remix.wav", "WAV (*.wav);;MP3 (*.mp3);;FLAC (*.flac)"
        )
        if not path:
            return
        try:
            export_audio(self._processed, self._sr, path)
        except Exception as exc:  # noqa: BLE001
            QtWidgets.QMessageBox.critical(self, "Export failed", str(exc))
            return
        self.status_label.setText(f"Exported → {os.path.basename(path)}")

    # --- rendering pipeline --------------------------------------------------
    def _request_render(self) -> None:
        if self._source is None:
            return
        self.status_label.setText("Processing…")
        if self._rendering:
            self._render_again = True
            return
        self._start_render()

    def _start_render(self) -> None:
        self._rendering = True
        self._render_again = False
        self._thread = RenderThread(self._source, self._sr, self._current_params())
        self._thread.done.connect(self._on_rendered)
        self._thread.start()

    def _on_rendered(self, processed: np.ndarray) -> None:
        self._rendering = False
        self._processed = processed
        self.player.set_audio(processed, self._sr)
        self._draw_waveform(processed)
        self.dur_label.setText(self._fmt_time(self.player.duration))
        self.status_label.setText("Ready")
        if self._render_again:
            self._start_render()

    # --- waveform + playhead -------------------------------------------------
    def _draw_waveform(self, audio_ch_first: np.ndarray) -> None:
        mono = audio_ch_first.mean(axis=0)
        n = len(mono)
        if n == 0:
            self._wave_curve.setData([], [])
            return
        bucket = max(1, n // WAVE_BUCKETS)
        usable = (n // bucket) * bucket
        peaks = np.abs(mono[:usable]).reshape(-1, bucket).max(axis=1)
        peaks = peaks / (peaks.max() or 1.0)
        x = np.arange(len(peaks))
        self._wave_curve.setData(x, peaks)
        self.plot.setXRange(0, len(peaks), padding=0)
        self._wave_span = len(peaks)

    def _update_playhead(self) -> None:
        if self._processed is None:
            return
        span = getattr(self, "_wave_span", WAVE_BUCKETS)
        self._playhead.setPos(self.player.fraction * span)
        self.pos_label.setText(self._fmt_time(self.player.position))
        if not self.player.is_playing:
            self.play_btn.setText("▶  Play")

    def _seek_from_click(self, event) -> None:
        if self._processed is None:
            return
        vb = self.plot.getViewBox()
        point = vb.mapSceneToView(event.scenePos())
        span = getattr(self, "_wave_span", WAVE_BUCKETS)
        self.player.seek_fraction(point.x() / span)

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        seconds = int(seconds)
        return f"{seconds // 60}:{seconds % 60:02d}"

    def closeEvent(self, event) -> None:  # noqa: N802
        self.player.close()
        super().closeEvent(event)
