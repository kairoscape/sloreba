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
TOKEN = "XDG_ACTIVATION_TOKEN"              # Qt reads it when a window asks to come forward, and removes it
ODD_FOR = 1.5                               # seconds before a lock without an owner counts as damaged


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
    odd_since = None
    while True:
        if lock.tryLock(0):
            return Listener(lock)
        owned = _owned(lock)
        if hand_over(path):
            return None
        now = time.monotonic()
        # Nobody has it, yet it can't be had: the file is damaged (a power cut), or there is no
        # place for it. While several copies start at once, Windows says so too, for a moment.
        odd_since = None if owned else odd_since or now
        if odd_since and now - odd_since > ODD_FOR:
            print(f"lock: {lock.error().name}, no owner", file=sys.stderr)
            lock.removeStaleLockFile()       # refuses if a running copy holds it after all
            if lock.tryLock(0):
                return Listener(lock)
            if lock.error() != QtCore.QLockFile.LockError.LockFailedError:
                return Listener(None)        # can't lock here at all: better two copies than none
        if now > until:
            if owned:
                raise NoAnswer
            return Listener(None)
        time.sleep(0.1)                      # it is just starting up, or just closing


def _lock() -> QtCore.QLockFile:
    place = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.TempLocation)
    lock = QtCore.QLockFile(os.path.join(place, _name() + ".lock"))
    lock.setStaleLockTime(0)                 # never by age; a crashed owner is still noticed
    return lock


def _owned(lock: QtCore.QLockFile) -> bool:
    """After a failed try: does the lock name a process?"""
    return lock.error() == QtCore.QLockFile.LockError.LockFailedError and _owner(lock) != 0


def _owner(lock: QtCore.QLockFile) -> int:
    """The process that holds the lock, or 0."""
    return lock.getLockInfo()[0]


def ask_to_quit(patience: float = 20.0) -> bool:
    """For the installers: close the running copy, if there is one, and wait until it is gone.
    False if it is saving a song or doesn't react."""
    lock = _lock()
    until = time.monotonic() + patience
    asked, owner, odd_since = False, 0, None
    while not lock.tryLock(0):
        if _owned(lock):
            owner, odd_since = _owner(lock) or owner, None
        else:
            odd_since = odd_since or time.monotonic()
            if time.monotonic() - odd_since > ODD_FOR:
                break                        # nobody there
        if not asked:
            answer = _send(QUIT)
            if answer.startswith(b"busy"):
                return False
            asked = answer.startswith(b"ok")
        if time.monotonic() > until:
            return False
        time.sleep(0.1)
    lock.unlock()                            # does nothing if it isn't ours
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
    # On Wayland only the program that was just opened may bring a window forward. It may pass that on.
    token = os.environ.get(TOKEN, "")
    return _send(f"{path}\0{token}" if token else path).startswith(b"ok")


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
    # The answer can be here already: waiting for more would then miss it.
    until = time.monotonic() + 5
    while not socket.canReadLine() and (left := until - time.monotonic()) > 0:
        if not socket.waitForReadyRead(max(1, int(left * 1000))):
            break
    return bytes(socket.readAll().data())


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
                path, _, token = path.partition("\0")
                if token:
                    os.environ[TOKEN] = token
                self.opened.emit(path)
                os.environ.pop(TOKEN, None)          # not for programs we start
            elif not busy:
                self.quit_asked.emit()

    def close(self) -> None:
        self._server.close()
        if self._lock is not None:
            self._lock.unlock()
