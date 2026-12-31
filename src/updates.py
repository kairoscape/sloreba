"""New versions: asks GitHub once a day, unless you turned that off in the settings. What people see of it
is in update_screen.py.

There is no server of our own. GitHub sees the computer's internet address, as with any website, and
nothing else is sent. A copy that was installed, on Windows or Linux, and an AppImage fetch the new version
and put it in place themselves; the portable zip and a copy from source open the download page.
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

from PySide6 import QtCore, QtGui, QtNetwork

from . import settings
from .about import log_folder
from .app import NAME, SLUG, URL, VERSION

LATEST = URL.replace("https://github.com/", "https://api.github.com/repos/") + "/releases/latest"
PAGE = f"{URL}/releases/latest"
FILE = f"{URL}/releases/download/v{{0}}/{{1}}"
FILES = {"setup": f"{NAME}-Setup-{{0}}.exe", "folder": f"{NAME}-{{0}}-linux-x86_64.tar.gz",
         "appimage": f"{NAME}-{{0}}-x86_64.AppImage"}
A_DAY = 24 * 3600
AN_HOUR = 3600 * 1000                        # milliseconds
SOON = 10_000                                # after starting: the first song goes first
NOTES = 8000                                 # letters of release notes worth keeping
PATIENCE = 180                               # seconds for the installer to close this copy
MOST = 1 << 20                               # bytes of an answer from GitHub worth reading (normally 10 kB)


def _numbers(version: str) -> tuple[int, ...] | None:
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", version)
    return tuple(int(n) for n in m.groups()) if m else None


def newer(version: str, than: str = VERSION) -> bool:
    a, b = _numbers(version), _numbers(than)
    return a is not None and b is not None and a > b


def _how() -> str:
    """Which of FILES updates this copy. "" if none does: the portable one has no uninstaller, for example."""
    if not hasattr(sys, "_MEIPASS"):
        return ""
    here = Path(sys.executable).resolve()
    if sys.platform == "win32":
        return "setup" if here.with_name("unins000.exe").exists() else ""
    image, inside = os.environ.get("APPIMAGE", ""), os.environ.get("APPDIR", "")
    # Another AppImage that started us, such as a terminal, leaves its own names in there.
    if image and inside and here.is_relative_to(Path(inside).resolve()):
        return "appimage" if os.access(image, os.W_OK) and os.access(Path(image).parent, os.W_OK) else ""
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return "folder" if here == (data / SLUG / "app" / SLUG).resolve() and _command().exists() else ""


def _command() -> Path:
    """What install.sh makes for starting the app."""
    return Path.home() / ".local" / "bin" / SLUG


def can_install() -> bool:
    return bool(_how())


def _file_name(version: str) -> str:
    return FILES[how].format(version) if (how := _how()) else ""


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
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)             # unpacked, and then the power went
        elif not (m := re.search(r"-(\d+\.\d+\.\d+)[-.]", path.name)) or not newer(m[1]):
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
    """state: "" (nothing to say), "found", "failed", "updated" (this is the first start of a new version),
    or one of UNDER_WAY."""

    UNDER_WAY = ("getting", "ready", "waiting", "installing")

    changed = QtCore.Signal()
    looked = QtCore.Signal(str)              # after check_now(): "new", "same", "busy" or "failed"
    wanted = QtCore.Signal(bool)             # show what is new: in the new version, or (False) in this one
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
        self.version, self.notes = settings.get("updates/found"), settings.get("updates/notes")
        self.installer = int(size) if (size := settings.get("updates/size")).isdecimal() else 0
        self.state = "updated" if self._is_new_here() else ""
        if self.on:
            self._show_found()
        self._path: Path | None = None       # the installer, once it is here
        self._installer: subprocess.Popen | None = None          # and while it is at work
        self._until = 0.0
        self._timer = QtCore.QTimer(self)
        self._timer.setTimerType(QtCore.Qt.TimerType.VeryCoarseTimer)
        self._timer.timeout.connect(self._maybe_look)
        self._again = QtCore.QTimer(self, singleShot=True)
        self._again.timeout.connect(self.install)
        self._first = QtCore.QTimer(self, singleShot=True)
        self._first.timeout.connect(self._begin)
        self._first.start(SOON)

    @staticmethod
    def _is_new_here() -> bool:
        """Is this the first start after an update? Not after installing it for the first time."""
        before = settings.get("updates/ran")
        if before == VERSION:
            return False
        settings.put("updates/ran", VERSION)
        # Before 0.13 only the version it was about to get was written down.
        return newer(VERSION, before) or (not before and settings.get("updates/found") == VERSION)

    def _begin(self) -> None:
        _clear_folder()
        if self.on:
            self._timer.start(AN_HOUR)
            self._maybe_look()

    @property
    def on(self) -> bool:
        return settings.get("updates/check") != "off"

    def set_on(self, on: bool) -> None:
        settings.put("updates/check", "on" if on else "off")
        if self.state == "found":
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
        self._keep(release)
        if self.state in ("found", "failed") or (self.state == "updated" and newer(self.version)):
            self._set("")
        self._show_found()
        return "new" if newer(self.version) else "same"

    def _keep(self, release: dict) -> None:
        self.version, self.notes, self.installer = release["version"], release["notes"], release["size"]
        for key, value in (("found", self.version), ("notes", self.notes), ("size", self.installer)):
            settings.put(f"updates/{key}", value)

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
        self._keep(release)
        self.size = release["size"]
        path = _folder() / _file_name(self.version)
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
        reply = self._get(FILE.format(self.version, path.name))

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
            if self._installer.poll() is None and time.monotonic() < self._until:
                self._again.start(1000)
            else:
                self._failed("the installer didn't close this copy")
            return
        if self._busy():
            self._again.start(1000)
            if self.state != "waiting":
                self._set("waiting")
            return
        try:
            self._installer = _start(self._path)
        except OSError as exc:
            self._failed(str(exc))
            return
        self._set("installing")
        self._until = time.monotonic() + PATIENCE
        self._again.start(1000)

    def closing(self, playing: bool) -> None:
        """The app is closing. If that is for the update, the music goes on in the new version."""
        if self.state == "installing" and playing:
            settings.put("updates/played", str(int(time.time())))

    @staticmethod
    def play_on() -> bool:
        """Did music play until the update a moment ago? Says so once."""
        at = settings.get("updates/played")
        settings.put("updates/played", "")
        return at.isdecimal() and 0 <= time.time() - int(at) < PATIENCE

    def stop(self) -> None:
        self._first.stop()
        self._timer.stop()
        self._again.stop()
        self._stop_reply()
        self._drop_file()


def _read(answer: bytes) -> dict | None:
    """Version, notes, and size and checksum of the installer. None if this isn't what GitHub normally says."""
    try:
        release = json.loads(answer)
        version = release["tag_name"].removeprefix("v")
        if _numbers(version) is None:
            return None
        setup = next((a for a in release["assets"] if a["name"] == _file_name(version)), {})
        checksum = re.fullmatch(r"sha256:([0-9a-f]{64})", setup.get("digest") or "")
        return {"version": version, "notes": str(release.get("body") or "")[:NOTES],
                "size": int(setup.get("size") or 0), "sha256": checksum[1] if checksum else ""}
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


# For sh. $1 is the download, $2 this process, $3 what opens the app, $4 a place to unpack. The slow part comes
# first, while the music still plays. If a step fails, the old copy is still there: it goes on, or opens again.
_AGAIN = """
kill -0 "$2" 2>/dev/null && exit 1
exec "$3"
"""
INSTALL = {
    "folder": """
rm -rf "$4"
mkdir -p "$4" && tar -xzf "$1" -C "$4" --strip-components=1 && bash "$4/install.sh" || echo "update: failed" >&2
rm -rf "$4"
""" + _AGAIN,
    "appimage": """
cp "$1" "$3.new" && chmod --reference="$3" "$3.new" && "$3" --quit && mv -f "$3.new" "$3" || echo "update: failed" >&2
rm -f "$3.new"
""" + _AGAIN,
}


def _start(installer: Path) -> subprocess.Popen:
    env = os.environ | {"PYINSTALLER_RESET_ENVIRONMENT": "1"}   # the app it opens is a new one, not our child
    if sys.platform != "win32":
        how = _how()
        opens = os.environ["APPIMAGE"] if how == "appimage" else str(_command())
        return subprocess.Popen(["sh", "-c", INSTALL[how], "sh", str(installer), str(os.getpid()), opens,
                                 str(installer.with_name("unpacked"))],
                                env=env, cwd=str(Path.home()), stdin=subprocess.DEVNULL, start_new_session=True)
    import ctypes

    ctypes.windll.kernel32.SetDllDirectoryW(None)               # it must not hold on to this app's files
    return subprocess.Popen([str(installer), "/SILENT", "/NORESTART", "/REOPEN=1"], env=env,
                            cwd=str(installer.parent))


def open_page() -> None:
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(PAGE))
