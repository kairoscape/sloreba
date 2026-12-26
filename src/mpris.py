"""Media controls on Linux (MPRIS, over D-Bus): the player in the desktop's notification area and on the lock
screen, the keyboard's media keys, and the buttons on headphones. The desktop does the rest.

Offered from the first song on. Nothing leaves the computer: the session bus is this user's own.
"""

from __future__ import annotations

import contextlib
import os
import sys
import tempfile

from PySide6 import QtCore, QtGui

from .app import NAME, SLUG
from .linux import LINUX

PATH = "/org/mpris/MediaPlayer2"
ROOT, PLAYER = "org.mpris.MediaPlayer2", "org.mpris.MediaPlayer2.Player"
LOOPS = {"off": "None", "all": "Playlist", "one": "Track"}
SECOND = 1_000_000                           # MPRIS counts in microseconds
Property, Slot = QtCore.Property, QtCore.Slot

if LINUX:
    from PySide6 import QtDBus

    @QtCore.ClassInfo({"D-Bus Interface": ROOT})
    class _Root(QtDBus.QDBusAbstractAdaptor):
        def __init__(self, controls: MediaControls) -> None:
            super().__init__(controls)
            self._do = controls.actions

        CanQuit = Property(bool, lambda self: True)
        CanRaise = Property(bool, lambda self: True)
        HasTrackList = Property(bool, lambda self: False)
        Identity = Property(str, lambda self: NAME)
        DesktopEntry = Property(str, lambda self: SLUG)
        SupportedUriSchemes = Property("QStringList", lambda self: ["file"])
        SupportedMimeTypes = Property("QStringList", lambda self: ["audio/mpeg", "audio/flac", "audio/ogg"])

        @Slot()
        def Raise(self) -> None:  # noqa: N802
            _later(self._do["raise"])

        @Slot()
        def Quit(self) -> None:  # noqa: N802
            _later(self._do["quit"])

    @QtCore.ClassInfo({"D-Bus Interface": PLAYER})
    class _Player(QtDBus.QDBusAbstractAdaptor):
        Seeked = QtCore.Signal("qlonglong")

        def __init__(self, controls: MediaControls) -> None:
            super().__init__(controls)
            self._controls, self._do = controls, controls.actions

        def _now(name):  # noqa: N805
            return lambda self: self._controls.state[name]

        def _change(name):  # noqa: N805
            return lambda self, value: _later(lambda: self._do[name](value))

        PlaybackStatus = Property(str, _now("PlaybackStatus"))
        LoopStatus = Property(str, _now("LoopStatus"), _change("loop"))
        Shuffle = Property(bool, _now("Shuffle"), _change("shuffle"))
        Volume = Property(float, _now("Volume"), _change("volume"))
        Metadata = Property("QVariantMap", _now("Metadata"))
        CanGoNext = Property(bool, _now("CanGoNext"))
        CanGoPrevious = Property(bool, _now("CanGoPrevious"))
        Position = Property("qlonglong", lambda self: self._controls.position())
        # The speed is one of Sloreba's sounds, not a way to hurry through a song.
        Rate = Property(float, lambda self: 1.0, lambda self, value: None)
        MinimumRate = Property(float, lambda self: 1.0)
        MaximumRate = Property(float, lambda self: 1.0)
        CanPlay = Property(bool, lambda self: True)
        CanPause = Property(bool, lambda self: True)
        CanSeek = Property(bool, lambda self: True)
        CanControl = Property(bool, lambda self: True)

        @Slot()
        def Next(self) -> None:  # noqa: N802
            _later(self._do["next"])

        @Slot()
        def Previous(self) -> None:  # noqa: N802
            _later(self._do["previous"])

        @Slot()
        def PlayPause(self) -> None:  # noqa: N802
            _later(self._do["play_pause"])

        @Slot()
        def Play(self) -> None:  # noqa: N802
            if self._controls.state["PlaybackStatus"] != "Playing":
                _later(self._do["play_pause"])

        @Slot()
        def Pause(self) -> None:  # noqa: N802
            if self._controls.state["PlaybackStatus"] == "Playing":
                _later(self._do["play_pause"])

        @Slot()
        def Stop(self) -> None:  # noqa: N802
            _later(self._do["stop"])

        @Slot("qlonglong")
        def Seek(self, offset: int) -> None:  # noqa: N802
            _later(lambda: self._do["move"](offset / SECOND))

        @Slot(QtDBus.QDBusObjectPath, "qlonglong")
        def SetPosition(self, track, position: int) -> None:  # noqa: N802
            if track.path() == self._controls.track and 0 <= position <= self._controls.length:     # not the last song
                _later(lambda: self._do["go_to"](position / SECOND))

        @Slot(str)
        def OpenUri(self, uri: str) -> None:  # noqa: N802
            path = QtCore.QUrl(uri).toLocalFile()
            if path:
                _later(lambda: self._do["open"](path))


def _later(what) -> None:
    """After the answer: some of these take a moment, or end the app."""
    QtCore.QTimer.singleShot(0, what)


class MediaControls(QtCore.QObject):
    """actions: play_pause, next, previous, stop, raise, quit, and with a value move and go_to (seconds as heard),
    open, volume, shuffle, loop. seconds: where the song is now, as heard."""

    def __init__(self, actions: dict, seconds, parent=None) -> None:
        super().__init__(parent)
        self.actions, self._seconds = actions, seconds
        self.on = False
        self.track, self.length, self._count, self._cover = "", 0, 0, ""
        self.state = {"PlaybackStatus": "Stopped", "LoopStatus": "None", "Shuffle": False, "Volume": 1.0,
                      "Metadata": {}, "CanGoNext": False, "CanGoPrevious": False}
        self._adaptors: tuple = ()

    def start(self) -> None:
        if self.on or not LINUX:
            return
        bus = QtDBus.QDBusConnection.sessionBus()
        if not bus.isConnected():
            return
        self._adaptors = self._adaptors or (_Root(self), _Player(self))
        own = f"{ROOT}.{SLUG}"
        # Two copies only run when no lock can be made; the second one then takes a name of its own.
        self.on = (bus.registerObject(PATH, self, QtDBus.QDBusConnection.RegisterOption.ExportAdaptors)
                   and (bus.registerService(own) or bus.registerService(f"{own}.instance{os.getpid()}")))
        if not self.on:
            print(f"media controls: {bus.lastError().message()}", file=sys.stderr)

    def stop(self) -> None:
        if self.on:
            self.on = False
            bus = QtDBus.QDBusConnection.sessionBus()
            for name in (f"{ROOT}.{SLUG}", f"{ROOT}.{SLUG}.instance{os.getpid()}"):
                bus.unregisterService(name)
            bus.unregisterObject(PATH)
        self._drop_cover()

    def position(self) -> int:
        return max(0, int(self._seconds() * SECOND))

    def set_song(self, title: str, artist: str | None, album: str, cover: QtGui.QImage | None) -> None:
        """Another song is open."""
        if not LINUX:
            return
        self._count += 1                                     # a new number, also for the same song again
        self.track = f"/org/kairoscape/{SLUG}/song/{self._count}"
        song = {"mpris:trackid": QtDBus.QDBusObjectPath(self.track), "xesam:title": title}
        if artist:
            song["xesam:artist"] = [artist]
        if album:
            song["xesam:album"] = album
        self._drop_cover()
        if cover is not None and (address := self._keep_cover(cover)):
            song["mpris:artUrl"] = address
        self.length = 0
        self._song = song

    def show(self, playing: bool, seconds: float, has_next: bool, has_previous: bool, volume: float,
             shuffle: bool, repeat: str) -> None:
        """Called often. Tells the desktop only what changed."""
        if not self.on or not self.track:
            return
        length = int(seconds * SECOND)
        new = {"PlaybackStatus": "Playing" if playing else "Paused", "LoopStatus": LOOPS.get(repeat, "None"),
               "Shuffle": bool(shuffle), "Volume": float(volume), "CanGoNext": bool(has_next),
               "CanGoPrevious": bool(has_previous)}
        changed = {k: v for k, v in new.items() if self.state[k] != v}
        if length != self.length or self.state["Metadata"].get("mpris:trackid") is not self._song["mpris:trackid"]:
            self.length = length
            changed["Metadata"] = self._song | {"mpris:length": length}
        if not changed:
            return
        self.state |= changed
        news = QtDBus.QDBusMessage.createSignal(PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged")
        news.setArguments([PLAYER, changed, _no_names()])
        QtDBus.QDBusConnection.sessionBus().send(news)

    def jumped(self) -> None:
        if self.on:
            self._adaptors[1].Seeked.emit(self.position())

    # --- cover -----------------------------------------------------------------------------
    def _keep_cover(self, cover: QtGui.QImage) -> str:
        """The desktop wants a file. It lies in this user's own folder in memory, and goes with the song."""
        folder = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.RuntimeLocation)
        try:
            handle, path = tempfile.mkstemp(prefix=f"{SLUG}-cover-", suffix=".jpg", dir=folder or None)
            os.close(handle)
        except OSError:
            return ""
        self._cover = path
        if not cover.save(path, "JPG", 88):
            self._drop_cover()
            return ""
        return QtCore.QUrl.fromLocalFile(path).toString()

    def _drop_cover(self) -> None:
        if self._cover:
            with contextlib.suppress(OSError):
                os.unlink(self._cover)
            self._cover = ""


def _no_names():
    """An empty list of names, which D-Bus must not take for a list of anything."""
    empty = QtDBus.QDBusArgument()
    empty.beginArray(QtCore.QMetaType(QtCore.QMetaType.Type.QString))
    empty.endArray()
    return empty
