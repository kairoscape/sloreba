"""New versions: asks GitHub once a day, if you said yes to that, and shows a quiet line when there is one.

There is no server of our own. GitHub sees the computer's internet address, as with any website, and
nothing else is sent. The installed Windows app can fetch and start the new installer itself;
everything else (portable, Linux, from source) opens the download page.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtNetwork, QtWidgets

from . import settings
from .about import log_folder
from .app import NAME, URL, VERSION
from .widgets import plain, set_role

LATEST = URL.replace("https://github.com/", "https://api.github.com/repos/") + "/releases/latest"
PAGE = f"{URL}/releases/latest"
FILE = f"{URL}/releases/download/v{{0}}/{NAME}-Setup-{{0}}.exe"
A_DAY = 24 * 3600
AN_HOUR = 3600 * 1000                        # milliseconds
SOON = 10_000                                # after starting: the first song goes first
MOST = 1 << 20                               # bytes of an answer from GitHub worth reading (normally 10 kB)


def _numbers(version: str) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", version)
    return tuple(int(n) for n in m.groups()) if m else None


def newer(version: str, than: str = VERSION) -> bool:
    a, b = _numbers(version), _numbers(than)
    return a is not None and b is not None and a > b


def can_install() -> bool:
    """Only the installed Windows app has an installer to update it: the portable one has no uninstaller."""
    return (sys.platform == "win32" and hasattr(sys, "_MEIPASS")
            and Path(sys.executable).with_name("unins000.exe").exists())


def secure() -> bool:
    """Are the parts for a safe connection here? On Windows, Windows' own."""
    ssl = QtNetwork.QSslSocket
    if sys.platform == "win32" and "schannel" in ssl.availableBackends() and ssl.activeBackend() != "schannel":
        ssl.setActiveBackend("schannel")
    return ssl.supportsSsl()


def _folder() -> Path:
    return log_folder() / "update"


def _clear_folder() -> None:
    """Remove installers that have done their work. One for a later version waits until it is wanted."""
    for path in _folder().glob("*"):
        if not newer(path.stem.rpartition("-")[2]):
            try:
                path.unlink()
            except OSError:
                pass                         # it may still be closing: next time


def _checksum(path: Path) -> str:
    try:
        with open(path, "rb") as f:
            return hashlib.file_digest(f, "sha256").hexdigest()
    except OSError:
        return ""


class Updates(QtCore.QObject):
    """state: "" (nothing to say), "ask", "found", "failed", or one of UNDER_WAY."""

    UNDER_WAY = ("getting", "ready", "waiting", "installing")

    changed = QtCore.Signal()
    looked = QtCore.Signal(str)              # after check_now(): "new", "same", "busy" or "failed"
    _way = QtCore.Signal(object)             # how to reach the internet from here

    def __init__(self, busy: Callable[[], bool], parent=None) -> None:
        super().__init__(parent)
        self._busy = busy                    # a song is being saved: don't close the app now
        self._net: QtNetwork.QNetworkAccessManager | None = None
        self._reply: QtNetwork.QNetworkReply | None = None
        self._then: Callable[[dict | None], None] | None = None      # what to do with GitHub's answer
        self._by_hand = False                # someone pressed Check now and waits for the answer
        self._way.connect(self._go)
        self._file = None
        self.got = self.size = 0
        self.version = settings.get("updates/found")
        self.state = "ask" if settings.get("updates/check") == "ask" else ""
        if self.on:
            self._show_found()
        self._path: Path | None = None       # the installer, once it is here
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(QtCore.Qt.TimerType.VeryCoarseTimer)
        self._timer.timeout.connect(self._maybe_look)
        self._again = QtCore.QTimer(self, singleShot=True)
        self._again.timeout.connect(self.install)
        QtCore.QTimer.singleShot(SOON, self, self._begin)

    def _begin(self) -> None:
        _clear_folder()
        if self.on:
            self._timer.start(AN_HOUR)
            self._maybe_look()

    @property
    def on(self) -> bool:
        return settings.get("updates/check") == "on"

    def set_on(self, on: bool) -> None:
        settings.put("updates/check", "on" if on else "off")
        if self.state in ("ask", "found"):
            self._set("")
        if on:
            self._timer.start(AN_HOUR)
            self._show_found()
            self._maybe_look()
        else:
            self._timer.stop()
            if self.state == "" and not self._by_hand:
                self._stop_reply()           # it was just looking

    def _set(self, state: str) -> None:
        self.state = state
        self.changed.emit()

    def _show_found(self) -> None:
        if self.state == "" and newer(self.version) and self.version != settings.get("updates/skipped"):
            self._set("found")

    def skip(self) -> None:
        """Say no more about this version. The next one shows up again."""
        settings.put("updates/skipped", self.version)
        self._set("")

    def hide(self) -> None:
        """Until the next look. What is downloaded already is kept."""
        self._set("")

    # --- is there a new one? -----------------------------------------------------------------
    def _maybe_look(self) -> None:
        if self.state in self.UNDER_WAY:
            return
        try:
            ago = time.time() - float(settings.get("updates/last") or 0)
        except ValueError:
            ago = A_DAY
        if not 0 <= ago < A_DAY and self._then is None and self._reply is None:   # below 0: the clock was wrong
            self._ask(self._looked)

    def check_now(self) -> None:
        if self.state in self.UNDER_WAY:
            self.looked.emit("busy")
            return

        def answered(release: dict | None) -> None:
            self._by_hand = False
            if release is not None:
                settings.put("updates/skipped", "")             # asked for: show that one again too
            self.looked.emit(self._looked(release))
        self._stop_reply()
        self._by_hand = True
        self._ask(answered)

    def _looked(self, release: dict | None) -> str:
        if release is None:
            return "failed"                  # offline, perhaps: the next look is in an hour
        settings.put("updates/last", str(int(time.time())))
        self.version = release["version"]
        settings.put("updates/found", self.version)
        if self.state in ("found", "failed"):
            self._set("")
        self._show_found()
        return "new" if newer(self.version) else "same"

    def _get(self, address: str) -> QtNetwork.QNetworkReply:
        request = QtNetwork.QNetworkRequest(QtCore.QUrl(address))
        request.setTransferTimeout(30_000)
        # Qt would add the computer's language and its own version.
        request.setRawHeader(b"User-Agent", NAME.encode())
        request.setRawHeader(b"Accept-Language", b"en")
        self._reply = self._net.get(request)
        return self._reply

    def _ask(self, then: Callable[[dict | None], None]) -> None:
        """Get the latest version from GitHub. First find out how: Windows may search the network for a
        proxy, and Qt would let the window freeze for as long as that takes."""
        self._then = then

        def look() -> None:
            query = QtNetwork.QNetworkProxyQuery(QtCore.QUrl(LATEST))
            way = QtNetwork.QNetworkProxyFactory.systemProxyForQuery(query)[0]
            try:
                self._way.emit(way)
            except RuntimeError:
                pass                         # the app has closed
        threading.Thread(target=look, daemon=True).start()

    def _go(self, way: QtNetwork.QNetworkProxy) -> None:
        then, self._then = self._then, None
        if then is None:
            return                           # cancelled
        if self._net is None:
            secure()
            self._net = QtNetwork.QNetworkAccessManager(self)
        self._net.setProxy(way)
        reply = self._get(LATEST)

        def done() -> None:
            if reply is not self._reply:
                return                       # cancelled
            self._reply = None
            reply.deleteLater()
            release = None
            if reply.error() == QtNetwork.QNetworkReply.NetworkError.NoError:
                release = _read(bytes(reply.read(MOST).data()))
            then(release)
        reply.finished.connect(done)

    def _stop_reply(self) -> None:
        self._then = None
        reply, self._reply = self._reply, None
        if reply is not None:
            reply.abort()
            reply.deleteLater()

    # --- fetch it and install it -------------------------------------------------------------
    def update(self) -> None:
        if self.state in self.UNDER_WAY:
            return
        if not can_install():
            open_page()
            return
        self._stop_reply()
        self.got = self.size = 0
        self._set("getting")
        self._ask(self._download)

    def cancel(self) -> None:
        if self.state == "waiting":
            self._again.stop()
            self._set("ready")
            return
        self._stop_reply()
        self._drop_file()
        self._set("found")

    def _failed(self, why: str) -> None:
        print(f"update: {why}", file=sys.stderr)
        self._stop_reply()
        self._drop_file()
        self._set("failed")

    def _drop_file(self) -> None:
        if self._file is not None:
            try:
                self._file.close()
            except OSError:
                pass                         # a full disk: that is why it is dropped
            self._file = None
            shutil.rmtree(_folder(), ignore_errors=True)

    def _download(self, release: dict | None) -> None:
        if release is None or not newer(release["version"]) or not release["sha256"]:
            self._failed("GitHub gave no usable answer")
            return
        self.version, self.size = release["version"], release["size"]
        path = _folder() / f"{NAME}-Setup-{self.version}.exe"
        if _checksum(path) == release["sha256"]:                # fetched earlier
            self._path = path
            self._set("ready")
            return
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self._file = open(path, "wb")    # noqa: SIM115
        except OSError as exc:
            self._failed(str(exc))
            return
        digest = hashlib.sha256()
        reply = self._get(FILE.format(self.version))

        def more() -> None:
            if reply is not self._reply:
                return
            piece = bytes(reply.readAll().data())
            self.got += len(piece)
            digest.update(piece)
            try:
                self._file.write(piece)
            except OSError as exc:           # the disk is full
                self._failed(str(exc))
                return
            if self.got > self.size:
                self._failed("the file is longer than GitHub said")
                return
            self.changed.emit()

        def done() -> None:
            more()
            if reply is not self._reply:
                return
            self._reply = None
            reply.deleteLater()
            if reply.error() != QtNetwork.QNetworkReply.NetworkError.NoError:
                self._failed(reply.errorString())
            elif self.got != self.size or digest.hexdigest() != release["sha256"]:
                self._failed("the file isn't the one GitHub described")
            else:
                try:
                    self._file.close()
                except OSError as exc:
                    self._failed(str(exc))
                    return
                self._file = None
                self._path = path
                self._set("ready")
        reply.readyRead.connect(more)
        reply.finished.connect(done)

    def install(self) -> None:
        """The installer closes this app, replaces it and opens it again. Only after a click: the music stops."""
        if self.state == "installing":
            self._failed("the installer didn't close this copy")
            return
        if self._busy():
            self._again.start(1000)
            if self.state != "waiting":
                self._set("waiting")
            return
        try:
            _start(self._path)
        except OSError as exc:
            self._failed(str(exc))
            return
        self._set("installing")
        self._again.start(120_000)

    def stop(self) -> None:
        """The app is closing."""
        self._timer.stop()
        self._again.stop()
        self._stop_reply()
        self._drop_file()


def _read(answer: bytes) -> dict | None:
    """Version, and size and checksum of the installer. None if this isn't what GitHub normally says."""
    try:
        release = json.loads(answer)
        version = release["tag_name"].removeprefix("v")
        if _numbers(version) is None:
            return None
        setup = next((a for a in release["assets"] if a["name"] == f"{NAME}-Setup-{version}.exe"), {})
        checksum = re.fullmatch(r"sha256:([0-9a-f]{64})", setup.get("digest") or "")
        return {"version": version, "size": int(setup.get("size") or 0), "sha256": checksum[1] if checksum else ""}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def _start(installer: Path) -> None:
    import ctypes

    ctypes.windll.kernel32.SetDllDirectoryW(None)               # it must not hold on to this app's files
    env = os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}   # the app it opens is a new one, not our child
    subprocess.Popen([str(installer), "/SILENT", "/NORESTART", "/REOPEN=1"], env=env, cwd=str(installer.parent))


def open_page() -> None:
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(PAGE))


class UpdateLine(QtWidgets.QWidget):
    """One quiet line at the bottom of the window. Not there when there is nothing to say."""

    def __init__(self, updates: Updates, parent=None) -> None:
        super().__init__(parent)
        self.updates = updates
        row = QtWidgets.QHBoxLayout(self)
        row.setContentsMargins(20, 6, 20, 12)
        row.setSpacing(14)
        self.text = plain(role="muted")
        self.yes, self.no = self._link(), self._link()
        row.addStretch(1)
        for w in (self.text, self.yes, self.no):
            row.addWidget(w)
        row.addStretch(1)
        self._yes = self._no = lambda: None
        self.yes.clicked.connect(lambda: self._yes())
        self.no.clicked.connect(lambda: self._no())
        updates.changed.connect(self.show_state)
        self.show_state()

    @staticmethod
    def _link() -> QtWidgets.QPushButton:
        b = set_role(QtWidgets.QPushButton(), "kind", "link")
        b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)        # after a click, Space still plays
        return b

    def show_state(self) -> None:
        u = self.updates
        new = f"{NAME} {u.version}"
        mb = f"{u.got / 1e6:.0f} of {u.size / 1e6:.0f} MB" if u.size else "…"
        text, yes, no = {
            "": ("", None, None),
            "ask": (f"Should {NAME} tell you about new versions?",
                    ("Yes", lambda: u.set_on(True)), ("No", lambda: u.set_on(False))),
            "found": (f"{new} is out.",
                      ("Update" if can_install() else "Download", u.update), ("Skip this one", u.skip)),
            "getting": (f"Getting {new}: {mb}", None, ("Cancel", u.cancel)),
            "ready": (f"{new} is ready.", (f"Restart {NAME}", u.install), ("Later", u.hide)),
            "waiting": ("The update starts when your song is saved.", None, ("Cancel", u.cancel)),
            "installing": (f"Installing. {NAME} opens again in a moment.", None, None),
            "failed": ("The update didn't work.", ("Open the download page", open_page), ("Not now", u.hide)),
        }[u.state]
        if self.text.text() != text:
            self.text.setText(text)
        for b, what in ((self.yes, yes), (self.no, no)):
            if what is not None and b.text() != what[0]:
                b.setText(what[0])
            b.setVisible(what is not None)
        self._yes, self._no = (what[1] if what else lambda: None for what in (yes, no))
        self.setVisible(bool(text))
