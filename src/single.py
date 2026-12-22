"""One running app: opening a second song hands it to the window that is already open."""

from __future__ import annotations

import getpass
import hashlib
import sys

from PySide6 import QtCore, QtNetwork

from .app import SLUG


def _name() -> str:
    try:
        user = getpass.getuser()
    except (KeyError, OSError):
        user = "user"
    return f"kairoscape-{SLUG}-{hashlib.sha256(user.encode()).hexdigest()[:12]}"


def hand_over(path: str) -> bool:
    """Send `path` ("" = just show the window) to a running copy. False if there is none."""
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(_name())
    if not socket.waitForConnected(500):
        return False
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # let the open window come forward
    socket.write(path.encode() + b"\n")
    sent = socket.waitForBytesWritten(1000)
    socket.waitForReadyRead(1000)                               # wait for "ok", then leave
    return sent


class Listener(QtCore.QObject):
    opened = QtCore.Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._server = QtNetwork.QLocalServer(self)
        self._server.setSocketOptions(QtNetwork.QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._connected)
        if not self._server.listen(_name()):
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
