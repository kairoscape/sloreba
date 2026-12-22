"""One running app: opening a second song hands it to the window that is already open."""

from __future__ import annotations

import getpass
import hashlib
import os
import sys
import time

from PySide6 import QtCore, QtNetwork

from .app import SLUG


class NoAnswer(Exception):
    """Another copy is running but doesn't react."""


def _name() -> str:
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = "user"
    return f"kairoscape-{SLUG}-{hashlib.sha256(user.encode()).hexdigest()[:12]}"


def become_the_app(path: str, patience: float = 10.0) -> Listener | None:
    """A Listener if this is the only copy. None if a running copy took `path` over.

    A lock decides who is first: opening five songs at once starts five copies at the same moment."""
    place = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.TempLocation)
    lock = QtCore.QLockFile(os.path.join(place, _name() + ".lock"))
    lock.setStaleLockTime(0)                 # never by age; a crashed owner is still noticed
    until = time.monotonic() + patience
    while True:
        if lock.tryLock(0):
            return Listener(lock)
        if lock.error() == QtCore.QLockFile.LockError.PermissionError:
            return Listener(None)            # can't lock here at all: better two copies than none
        if hand_over(path):
            return None
        if time.monotonic() > until:
            raise NoAnswer
        time.sleep(0.1)                      # it is just starting up, or just closing


def hand_over(path: str) -> bool:
    """Send `path` ("" = just show the window) to the running copy. True once it said "ok"."""
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(_name())
    if not socket.waitForConnected(500):
        return False
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # let the open window come forward
    socket.write(path.encode() + b"\n")
    socket.waitForBytesWritten(1000)
    return bool(socket.waitForReadyRead(5000) and bytes(socket.readAll().data()).startswith(b"ok"))


class Listener(QtCore.QObject):
    opened = QtCore.Signal(str)

    def __init__(self, lock: QtCore.QLockFile | None = None, parent=None) -> None:
        super().__init__(parent)
        self._lock = lock
        self._server = QtNetwork.QLocalServer(self)
        self._server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._connected)
        if lock is not None:
            QtNetwork.QLocalServer.removeServer(_name())        # left behind by a crash (Linux)
        self._server.listen(_name())

    def _connected(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.readyRead.connect(lambda s=socket: self._read(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.canReadLine():
                self._read(socket)

    def _read(self, socket) -> None:
        if socket.canReadLine():
            path = bytes(socket.readLine().data()).decode(errors="replace").rstrip("\n")
            socket.write(b"ok\n")
            socket.flush()
            self.opened.emit(path)

    def close(self) -> None:
        self._server.close()
        if self._lock is not None:
            self._lock.unlock()
