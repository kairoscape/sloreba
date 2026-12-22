"""The keyboard's play/pause, next and previous keys, also while another app is in front.

Windows only for now. On Linux the desktop hands these keys to players over MPRIS (D-Bus).
The keys are taken when the first song plays and given back when the app quits; if another
player already holds them, it keeps them.
"""

from __future__ import annotations

import sys

from PySide6 import QtCore

_WM_HOTKEY = 0x0312
_NO_REPEAT = 0x4000
_FIRST_ID = 0x51B0
_KEYS = {0xB3: "play_pause", 0xB0: "next", 0xB1: "previous", 0xB2: "stop"}   # VK_MEDIA_*


class MediaKeys(QtCore.QAbstractNativeEventFilter):
    def __init__(self, actions: dict) -> None:
        super().__init__()
        self._actions = actions
        self._ids: dict[int, str] = {}

    def start(self) -> None:
        if sys.platform != "win32" or self._ids:
            return
        import ctypes

        for i, (vk, name) in enumerate(_KEYS.items()):
            if ctypes.windll.user32.RegisterHotKey(None, _FIRST_ID + i, _NO_REPEAT, vk):
                self._ids[_FIRST_ID + i] = name
        QtCore.QCoreApplication.instance().installNativeEventFilter(self)

    def stop(self) -> None:
        if not self._ids:
            return
        import ctypes

        for i in self._ids:
            ctypes.windll.user32.UnregisterHotKey(None, i)
        self._ids.clear()
        QtCore.QCoreApplication.instance().removeNativeEventFilter(self)

    def nativeEventFilter(self, kind, message):  # noqa: N802
        if self._ids and bytes(kind) in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
            from ctypes import wintypes

            msg = wintypes.MSG.from_address(int(message))
            name = self._ids.get(msg.wParam) if msg.message == _WM_HOTKEY else None
            if name in self._actions:
                QtCore.QTimer.singleShot(0, self._actions[name])
                return True, 0
        return False, 0
