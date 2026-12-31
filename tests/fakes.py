"""A pretend sound card and quick songs, so the whole app can be tested without speakers."""

from __future__ import annotations

import os
import tempfile
import threading
import time
from pathlib import Path
from unittest import mock

import numpy as np

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pedalboard.io import AudioFile  # noqa: E402
from PySide6 import QtCore, QtWidgets  # noqa: E402

from src import player as player_module, settings  # noqa: E402

_app = None


def app() -> QtWidgets.QApplication:
    global _app
    _app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    _app.setQuitOnLastWindowClosed(False)
    return _app


def pump(until=lambda: False, seconds: float = 20.0) -> bool:
    """Run the app until something is true. Patient: the computer may be busy with other things."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app().processEvents(QtCore.QEventLoop.ProcessEventsFlag.AllEvents, 10)
        if until():
            return True
        time.sleep(0.002)
    return bool(until())


class Card:
    """What is plugged in, shared by every FakeStream. Runs 20 times faster than real time."""

    def __init__(self) -> None:
        self.present = True
        self.name = "speakers"
        self.opened = 0


class FakeStream:
    def __init__(self, card: Card, sr: int, callback) -> None:
        if not card.present:
            raise OSError("Error querying device -1")
        card.opened += 1
        self.card, self.sr, self.callback = card, sr, callback
        self.active = False
        self._mine = True                # unplugging kills this stream for good

    def start(self) -> None:
        self.active = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self) -> None:
        out = np.zeros((player_module.BLOCK, 2), np.float32)
        while self.active and self._mine:
            if not self.card.present:
                self._mine = False       # like a real unplugged device: silence, no error
                return
            self.callback(out, player_module.BLOCK, None, None)
            time.sleep(player_module.BLOCK / self.sr / 20)

    def close(self) -> None:
        self.active = False


def song(path: Path, seconds: float = 1.0, sr: int = 22050, hz: float = 220.0, channels: int = 2) -> str:
    t = np.arange(int(sr * seconds)) / sr
    path.parent.mkdir(parents=True, exist_ok=True)
    with AudioFile(str(path), "w", samplerate=sr, num_channels=channels) as f:
        f.write(np.stack([0.3 * np.sin(2 * np.pi * hz * t)] * channels).astype(np.float32))
    return str(path)


class Sandbox:
    """Temporary folder and settings, a fake sound card, and no real tray icon, hotkeys or media controls."""

    def __enter__(self) -> "Sandbox":
        app()
        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self._tmp.name)
        self.card = Card()
        QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope,
                                 str(self.dir / "settings"))
        self._patches = [
            mock.patch.object(player_module, "_open_output", lambda sr, cb: FakeStream(self.card, sr, cb)),
            mock.patch.object(player_module, "_refresh_devices", lambda: None),
            mock.patch.object(player_module, "SILENT_FOR", 0.2),
            mock.patch.object(player_module, "LOOK_EVERY", 0.05),
            mock.patch("src.updates.LATEST", "http://127.0.0.1:9/"),     # the tests never ask the real GitHub
            mock.patch("src.default_device.current", lambda: self.card.name),
            mock.patch("src.tray.Tray.available", staticmethod(lambda: False)),
            mock.patch("src.media_keys.MediaKeys.start", lambda self: None),
            mock.patch("src.mpris.MediaControls.start", lambda self: None),
            mock.patch("src.linux.go_first", lambda thread: False),
            mock.patch("src.linux.calm", lambda: False),
        ]
        for p in self._patches:
            p.start()
        settings._cache.clear()
        settings.set_save_dir(self.dir / "saved")
        self.windows = []
        return self

    def window(self, path=None):
        from src.main_window import MainWindow

        w = MainWindow(open_path=str(path) if path else None)
        w.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        self.windows.append(w)
        return w

    def __exit__(self, *exc) -> None:
        for w in self.windows:
            w.shut_down()
        if self.windows:
            from src.main_window import _running

            for worker in list(_running):                # still reading a song: Python must not end under it
                worker.wait(10_000)
        pump(seconds=0.05)
        for p in self._patches:
            p.stop()
        self._tmp.cleanup()
