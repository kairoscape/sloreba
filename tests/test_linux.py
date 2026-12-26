"""The desktop's media controls, wallpaper, and the rest that only Linux has."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtGui

from src import linux, settings, single
from src.mpris import SECOND, MediaControls

from .fakes import Sandbox, app, pump, song


@unittest.skipUnless(linux.LINUX, "Linux only")
class ControlsTest(unittest.TestCase):
    """The controls as the desktop sees them, without a real D-Bus."""

    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)
        self.sent = []
        bus = mock.MagicMock()
        bus.send = lambda m: self.sent.append(m.arguments()[1])
        for p in (mock.patch("PySide6.QtDBus.QDBusConnection.sessionBus", lambda: bus),
                  mock.patch.object(MediaControls, "start", self.start)):
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def start(controls) -> None:
        from src import mpris

        controls._adaptors = controls._adaptors or (mpris._Root(controls), mpris._Player(controls))
        controls.on = True

    def open(self):
        for i in (1, 2, 3):
            song(self.box.dir / "Album" / f"{i} Song {i}.wav", 60)
        w = self.box.window(self.box.dir / "Album" / "1 Song 1.wav")
        self.assertTrue(pump(lambda: w.player.is_playing and w.media_controls.state["PlaybackStatus"] == "Playing"))
        return w, w.media_controls, w.media_controls._adaptors[1]

    def test_shows_the_song_and_does_as_told(self):
        w, controls, player = self.open()
        self.assertEqual(player.Metadata["xesam:title"], "Song 1")
        self.assertEqual(player.Metadata["xesam:album"], "Album")
        self.assertEqual(player.Metadata["mpris:length"], 60 * SECOND)
        self.assertTrue(player.CanGoNext)
        player.Play()                                        # it plays already: nothing changes
        pump(seconds=0.05)
        self.assertTrue(w.player.is_playing)
        player.Pause()
        self.assertTrue(pump(lambda: player.PlaybackStatus == "Paused"))
        player.Pause()
        pump(seconds=0.05)
        self.assertFalse(w.player.is_playing)
        player.PlayPause()
        self.assertTrue(pump(lambda: player.PlaybackStatus == "Playing"))
        player.Next()
        self.assertTrue(pump(lambda: player.Metadata["xesam:title"] == "Song 2"))

    def test_only_says_what_changed(self):
        w, controls, player = self.open()
        player.Pause()
        self.assertTrue(pump(lambda: player.PlaybackStatus == "Paused"))
        self.sent.clear()
        for _ in range(5):
            w._tick()
        self.assertEqual(self.sent, [])
        player.Volume = 0.5
        player.LoopStatus = "Track"
        player.Shuffle = True
        self.assertTrue(pump(lambda: settings.get("play/shuffle")))
        w._tick()
        told = {k: v for d in self.sent for k, v in d.items()}
        self.assertEqual((told["Volume"], told["LoopStatus"], told["Shuffle"]), (0.5, "Track", True))
        self.assertNotIn("Metadata", told)
        self.assertEqual(settings.get("play/repeat"), "one")

    def test_jumps_in_the_time_that_is_heard(self):
        w, controls, player = self.open()
        player.Pause()
        self.assertTrue(pump(lambda: player.PlaybackStatus == "Paused"))
        w._set(speed=0.5)
        w._tick()
        self.assertEqual(player.Metadata["mpris:length"], 120 * SECOND)
        from PySide6.QtDBus import QDBusObjectPath

        player.SetPosition(QDBusObjectPath("/another/song"), 90 * SECOND)
        pump(seconds=0.05)
        self.assertLess(player.Position, 60 * SECOND)
        player.SetPosition(QDBusObjectPath(controls.track), 90 * SECOND)
        self.assertTrue(pump(lambda: abs(player.Position - 90 * SECOND) < SECOND))
        self.assertAlmostEqual(w.player.position_seconds, 45, delta=0.5)
        player.Seek(-30 * SECOND)
        self.assertTrue(pump(lambda: abs(player.Position - 60 * SECOND) < SECOND))

    def test_the_cover_goes_with_its_song(self):
        app()
        controls = MediaControls({}, lambda: 0.0)
        image = QtGui.QImage(64, 64, QtGui.QImage.Format.Format_RGB32)
        image.fill(QtGui.QColor("#336699"))
        with mock.patch.object(QtCore.QStandardPaths, "writableLocation", lambda _where: str(self.box.dir)):
            controls.set_song("A", None, "", image)
            first = Path(QtCore.QUrl(controls._song["mpris:artUrl"]).toLocalFile())
            self.assertTrue(first.exists())
            self.assertEqual(first.stat().st_mode & 0o077, 0)            # nobody else's business
            controls.set_song("B", None, "", None)
            self.assertFalse(first.exists())
            self.assertNotIn("mpris:artUrl", controls._song)


@unittest.skipUnless(linux.LINUX, "Linux only")
class DesktopTest(unittest.TestCase):
    def wallpaper(self, desktop: str = "ubuntu:GNOME", scheme: str = "default", options: str = "zoom") -> str:
        said = {"org.gnome.desktop.background": f"org.gnome.desktop.background picture-uri 'file://{self.day}'\n"
                                                f"org.gnome.desktop.background picture-uri-dark 'file://{self.night}'\n"
                                                f"org.gnome.desktop.background picture-opacity uint32 100\n"
                                                f"org.gnome.desktop.background picture-options '{options}'\n",
                "org.gnome.desktop.interface": f"org.gnome.desktop.interface color-scheme '{scheme}'\n"}
        with mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": desktop}), \
                mock.patch.object(linux.subprocess, "run", lambda args, **_: mock.Mock(stdout=said[args[-1]])):
            return linux.wallpaper()

    def test_finds_the_picture_for_day_and_night(self):
        with tempfile.TemporaryDirectory() as d:
            self.day, self.night = f"{d}/my%20day.png", f"{d}/night.png"
            for name in ("my day.png", "night.png"):
                (Path(d) / name).write_bytes(b"x")
            self.assertEqual(self.wallpaper(), f"{d}/my day.png")
            self.assertEqual(self.wallpaper(scheme="prefer-dark"), f"{d}/night.png")
            self.assertEqual(self.wallpaper(options="none"), "")
            self.assertEqual(self.wallpaper(desktop="KDE"), "")

    def test_a_desktop_without_these_services_is_no_problem(self):
        with mock.patch.object(linux.subprocess, "run", side_effect=FileNotFoundError), \
                mock.patch.object(linux.os, "setpriority", side_effect=PermissionError), \
                mock.patch.dict(os.environ, {"XDG_CURRENT_DESKTOP": "GNOME"}):
            self.assertFalse(linux.go_first(threading.get_native_id()))
            self.assertEqual(linux.wallpaper(), "")

    def test_programs_we_start_do_not_go_by_our_name(self):
        ours = ("PIPEWIRE_ALSA", "PULSE_PROP")
        with mock.patch.dict(os.environ):
            for name in ours:
                os.environ.pop(name, None)
            os.environ["PULSE_PROP"] = "media.role=test"               # someone's own wish stays
            with linux.introduced():
                self.assertIn("Sloreba", os.environ["PIPEWIRE_ALSA"])
                self.assertEqual(os.environ["PULSE_PROP"], "media.role=test")
            self.assertNotIn("PIPEWIRE_ALSA", os.environ)
            self.assertEqual(os.environ["PULSE_PROP"], "media.role=test")

    def test_starts_without_a_session_bus(self):
        env = os.environ | {"DBUS_SESSION_BUS_ADDRESS": "unix:path=/nowhere", "QT_QPA_PLATFORM": "offscreen"}
        code = ("import os; from src import linux; from PySide6 import QtWidgets\n"
                "with linux.like_the_desktop(): QtWidgets.QApplication([])\n"
                "linux.calm(); print(os.environ.get(linux.THEME))")
        done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((done.returncode, done.stdout.strip()), (0, str(os.environ.get(linux.THEME))), done.stderr)


class TokenTest(unittest.TestCase):
    def test_the_right_to_come_forward_is_passed_on(self):
        app()
        seen, sent = [], []
        with mock.patch.object(single, "_send", lambda m: sent.append(m) or b"ok\n"), \
                mock.patch.dict(os.environ, {single.TOKEN: "abc"}):
            self.assertTrue(single.hand_over("/music/a song.mp3"))
        listener = single.Listener.__new__(single.Listener)
        QtCore.QObject.__init__(listener)
        listener.busy = lambda: False
        listener.opened.connect(lambda path: seen.append((path, os.environ.get(single.TOKEN))))
        socket = mock.Mock(canReadLine=lambda: True)
        with mock.patch.dict(os.environ):
            os.environ.pop(single.TOKEN, None)
            for message in (sent[0], "/music/plain.mp3", ""):
                socket.readLine = lambda m=message: QtCore.QByteArray(m.encode() + b"\n")
                listener._read(socket)
            self.assertNotIn(single.TOKEN, os.environ)
        self.assertEqual(seen, [("/music/a song.mp3", "abc"), ("/music/plain.mp3", None), ("", None)])


if __name__ == "__main__":
    unittest.main()
