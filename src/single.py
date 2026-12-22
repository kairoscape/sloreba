"""One running app: opening a second song hands it to the window that is already open."""

from __future__ import annotations

import getpass
import hashlib
import os
import sys
import time

from PySide6 import QtCore, QtNetwork

from .app import SLUG


QUIT = "\0quit"                             # never a file name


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
    lock = _lock()
    until = time.monotonic() + patience
    unowned = 0
    while True:
        if lock.tryLock(0):
            return Listener(lock)
        if lock.error() != QtCore.QLockFile.LockError.LockFailedError:
            return Listener(None)            # can't lock here at all: better two copies than none
        if hand_over(path):
            return None
        # A lock that names nobody is damaged (a power cut), unless its owner is just writing it.
        unowned = unowned + 1 if not _owner(lock) else 0
        if unowned > 5:
            lock.removeStaleLockFile()
            return Listener(lock if lock.tryLock(0) else None)
        if time.monotonic() > until:
            raise NoAnswer
        time.sleep(0.1)                      # it is just starting up, or just closing


def _lock() -> QtCore.QLockFile:
    place = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.TempLocation)
    lock = QtCore.QLockFile(os.path.join(place, _name() + ".lock"))
    lock.setStaleLockTime(0)                 # never by age; a crashed owner is still noticed
    return lock


def _owner(lock: QtCore.QLockFile) -> int:
    """The process that holds the lock, or 0."""
    return lock.getLockInfo()[0]


def ask_to_quit(patience: float = 20.0) -> bool:
    """For the installers: close the running copy, if there is one, and wait until it is gone.
    False if it is saving a song or doesn't react."""
    lock = _lock()
    until = time.monotonic() + patience
    asked, owner = False, 0
    while not lock.tryLock(0):
        if lock.error() != QtCore.QLockFile.LockError.LockFailedError or not (_owner(lock) or owner):
            return True                      # nobody there
        owner = _owner(lock) or owner
        if not asked:
            answer = _send(QUIT)
            if answer.startswith(b"busy"):
                return False
            asked = answer.startswith(b"ok")
        if time.monotonic() > until:
            return False
        time.sleep(0.1)
    lock.unlock()
    while owner and _alive(owner):           # its files are in use until the very end
        if time.monotonic() > until:
            return False
        time.sleep(0.1)
    return True


def _alive(pid: int) -> bool:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        k32 = ctypes.windll.kernel32
        k32.OpenProcess.restype = wintypes.HANDLE
        k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
        k32.CloseHandle.argtypes = (wintypes.HANDLE,)
        handle = k32.OpenProcess(0x00100000, False, pid)            # SYNCHRONIZE
        if not handle:
            return False
        running = k32.WaitForSingleObject(handle, 0) == 0x102       # WAIT_TIMEOUT
        k32.CloseHandle(handle)
        return running
    try:
        os.kill(pid, 0)
        with open(f"/proc/{pid}/stat", encoding="utf-8", errors="replace") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"     # Z: ended, not yet cleared away
    except OSError:
        return False


def hand_over(path: str) -> bool:
    """Send `path` ("" = just show the window) to the running copy. True once it said "ok"."""
    return _send(path).startswith(b"ok")


def _send(message: str) -> bytes:
    socket = QtNetwork.QLocalSocket()
    socket.connectToServer(_name())
    if not socket.waitForConnected(500):
        return b""
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.AllowSetForegroundWindow(-1)       # let the open window come forward
    socket.write(message.encode() + b"\n")
    socket.waitForBytesWritten(1000)
    return bytes(socket.readAll().data()) if socket.waitForReadyRead(5000) else b""


class Listener(QtCore.QObject):
    opened = QtCore.Signal(str)
    quit_asked = QtCore.Signal()

    def __init__(self, lock: QtCore.QLockFile | None = None, parent=None) -> None:
        super().__init__(parent)
        self.busy = lambda: False                # True: don't quit now, a song is being saved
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
            leaving = path == QUIT
            busy = leaving and self.busy()
            socket.write(b"busy\n" if busy else b"ok\n")
            socket.flush()
            if not leaving:
                self.opened.emit(path)
            elif not busy:
                self.quit_asked.emit()

    def close(self) -> None:
        self._server.close()
        if self._lock is not None:
            self._lock.unlock()
