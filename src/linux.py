"""What Linux desktops offer a music player: going first when the computer is busy, a name in the sound
settings, and whether to save energy, hold still, or show another wallpaper.

Everything here is optional: where a service is missing, Sloreba goes on without it.
"""

from __future__ import annotations

import ast
import contextlib
import ctypes
import os
import subprocess
import sys

from .app import NAME, SLUG

LINUX = sys.platform.startswith("linux")
NICE = -11                                   # as music players and sound servers have


# --- sound ---------------------------------------------------------------------------------
def go_first(thread: int) -> bool:
    """Give one of our threads its turn before ordinary work. A user may not do that directly, but may ask
    RealtimeKit, which every desktop with PipeWire or PulseAudio has. Takes a few milliseconds."""
    try:
        os.setpriority(os.PRIO_PROCESS, thread, NICE)        # on Linux a thread has its own
        return True
    except OSError:
        pass
    service = "org.freedesktop.RealtimeKit1"
    try:
        return subprocess.run(
            ["dbus-send", "--system", "--print-reply", "--reply-timeout=2000", f"--dest={service}",
             "/org/freedesktop/RealtimeKit1", f"{service}.MakeThreadHighPriorityWithPID",
             f"uint64:{os.getpid()}", f"uint64:{thread}", f"int32:{NICE}"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@contextlib.contextmanager
def introduced():
    """While the sound is being opened: who is asking. Otherwise the volume settings list "ALSA plug-in".
    Only then, because programs we start, such as the browser, would go by our name too."""
    names = {
        "PIPEWIRE_ALSA": f'{{ application.name = "{NAME}" node.name = "{SLUG}" node.description = "{NAME}" '
                         f'media.name = "Music" media.role = "Music" application.icon-name = "{SLUG}" }}',
        "PULSE_PROP": f"application.name='{NAME}' media.role=music application.icon_name={SLUG}",
    }
    names = {k: v for k, v in names.items() if LINUX and k not in os.environ}
    os.environ.update(names)
    try:
        yield
    finally:
        for name in names:
            os.environ.pop(name, None)


# --- memory --------------------------------------------------------------------------------
def give_back_memory() -> None:
    """Opening a song needs several times its size for a moment. The C library keeps that for later; a player
    that then runs for hours should not."""
    if LINUX:
        with contextlib.suppress(OSError, AttributeError):       # another C library than glibc
            ctypes.CDLL(None).malloc_trim(0)


# --- desktop -------------------------------------------------------------------------------
THEME = "QT_QPA_PLATFORMTHEME"


@contextlib.contextmanager
def like_the_desktop():
    """While Qt starts: take light or dark and the file dialogs from the desktop's portal, which every kind of
    desktop has nowadays. Qt's other way is a whole GTK, and the wrong one for most of them."""
    ours = LINUX and THEME not in os.environ and _has_portal()
    if ours:
        os.environ[THEME] = "xdgdesktopportal"
    try:
        yield
    finally:
        if ours:                                             # not for programs we start
            os.environ.pop(THEME, None)


def _has_portal() -> bool:
    from PySide6 import QtDBus

    bus = QtDBus.QDBusConnection.sessionBus()
    if not bus.isConnected():
        return False
    ask = QtDBus.QDBusMessage.createMethodCall("org.freedesktop.DBus", "/org/freedesktop/DBus",
                                               "org.freedesktop.DBus", "ListActivatableNames")
    names = bus.call(ask, QtDBus.QDBus.CallMode.Block, 1000).arguments()
    return bool(names) and "org.freedesktop.portal.Desktop" in names[0]


class _Calm:
    """Asks in the background: a desktop that is slow to answer must not hold up the window."""

    def __init__(self) -> None:
        self._said: dict[str, bool] = {}
        self._waiting: dict[str, object] = {}

    def look(self) -> bool:
        from PySide6 import QtDBus

        portal = ("org.freedesktop.portal.Desktop", "/org/freedesktop/portal/desktop",
                  "org.freedesktop.portal.Settings", "ReadOne")
        session, system = QtDBus.QDBusConnection.sessionBus(), QtDBus.QDBusConnection.systemBus()
        self._ask("animations", session, portal, ["org.gnome.desktop.interface", "enable-animations"],
                  lambda v: v is False)
        self._ask("motion", session, portal, ["org.freedesktop.appearance", "reduced-motion"], lambda v: v == 1)
        self._ask("energy", system, ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles",
                                     "org.freedesktop.DBus.Properties", "Get"),
                  ["net.hadess.PowerProfiles", "ActiveProfile"], lambda v: v == "power-saver")
        return any(self._said.values())

    def _ask(self, what: str, bus, where: tuple, about: list, means) -> None:
        from PySide6 import QtDBus

        if what in self._waiting or not bus.isConnected():
            return
        message = QtDBus.QDBusMessage.createMethodCall(*where)
        message.setArguments(about)
        watcher = QtDBus.QDBusPendingCallWatcher(bus.asyncCall(message, 2000))

        def answered(*_args) -> None:
            self._waiting.pop(what, None)
            reply = watcher.reply()
            if reply.type() != QtDBus.QDBusMessage.MessageType.ReplyMessage or not reply.arguments():
                self._said[what] = False                     # this desktop doesn't know such a thing
                return
            value = reply.arguments()[0]
            self._said[what] = means(value.variant() if hasattr(value, "variant") else value)

        self._waiting[what] = watcher                        # kept until it answers
        watcher.finished.connect(answered)


_calm = _Calm()


def calm() -> bool:
    """Is the desktop saving energy, or are animations off? As it was a moment ago: call it regularly."""
    return LINUX and _calm.look()


def _settings(schema: str) -> dict[str, object]:
    done = subprocess.run(["gsettings", "list-recursively", schema], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, timeout=3)
    found = {}
    for line in done.stdout.splitlines():
        _, key, value = (*line.split(" ", 2), "", "")[:3]
        with contextlib.suppress(ValueError, SyntaxError):   # numbers with a type in front: not needed here
            found[key] = ast.literal_eval(value)
    return found


def wallpaper() -> str:
    """The desktop picture's file on GNOME (Ubuntu's desktop), or "". Not on the main thread: it takes a moment."""
    from urllib.parse import unquote, urlsplit

    if not LINUX or "GNOME" not in os.environ.get("XDG_CURRENT_DESKTOP", "").upper().split(":"):
        return ""
    try:
        screen = _settings("org.gnome.desktop.background")
        if screen.get("picture-options") == "none":          # a plain colour
            return ""
        dark = _settings("org.gnome.desktop.interface").get("color-scheme") == "prefer-dark"
    except (OSError, subprocess.SubprocessError):
        return ""
    address = urlsplit(str(screen.get("picture-uri-dark" if dark else "picture-uri") or ""))
    path = unquote(address.path) if address.scheme in ("file", "") else ""
    return path if os.path.isfile(path) else ""
