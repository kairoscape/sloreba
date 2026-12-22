"""The icon in the system tray: what's playing, and the controls, while the window is closed."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from . import settings
from .app import NAME
from .widgets import soft_menu


class Tray(QtCore.QObject):
    show_window = QtCore.Signal()
    toggle_window = QtCore.Signal()
    play_pause = QtCore.Signal()
    next = QtCore.Signal()
    previous = QtCore.Signal()
    show_mini = QtCore.Signal()
    about = QtCore.Signal()
    quit = QtCore.Signal()

    def __init__(self, icon: QtGui.QIcon, sound_menu: QtWidgets.QMenu, parent=None) -> None:
        super().__init__(parent)
        self.icon = QtWidgets.QSystemTrayIcon(icon, self)
        self.menu = soft_menu(QtWidgets.QMenu())
        self._title = self.menu.addAction("Nothing playing")
        self._title.setEnabled(False)
        self.menu.addSeparator()
        self._play = self.menu.addAction("Play", self.play_pause.emit)
        self._next = self.menu.addAction("Next song", self.next.emit)
        self._prev = self.menu.addAction("Previous song", self.previous.emit)
        self._sound = self.menu.addMenu(sound_menu)
        self.menu.addSeparator()
        self._mini = self.menu.addAction("Floating player", self.show_mini.emit)
        self.menu.addAction(f"Open {NAME}", self.show_window.emit)
        self._stay = self.menu.addAction("Keep playing when the window is closed")
        self._stay.setCheckable(True)
        self._stay.setChecked(settings.get("window/close_to_tray"))
        self._stay.toggled.connect(lambda on: settings.put("window/close_to_tray", on))
        self.menu.addSeparator()
        self.menu.addAction(f"About {NAME}", self.about.emit)
        self.menu.addAction(f"Quit {NAME}", self.quit.emit)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._activated)
        self.icon.messageClicked.connect(self.show_window)
        self.set_song("", False, False, False)
        self.icon.show()

    @staticmethod
    def available() -> bool:
        return QtWidgets.QSystemTrayIcon.isSystemTrayAvailable()

    def _activated(self, reason) -> None:
        if reason == QtWidgets.QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_window.emit()
        elif reason == QtWidgets.QSystemTrayIcon.ActivationReason.MiddleClick:
            self.play_pause.emit()

    def set_song(self, title: str, playing: bool, has_next: bool, has_previous: bool) -> None:
        loaded = bool(title)
        short = title if len(title) <= 60 else title[:59] + "…"
        self._title.setText(short.replace("&", "&&") if loaded else "Nothing playing")
        self._play.setText("Pause" if playing else "Play")
        for action, on in ((self._play, loaded), (self._mini, loaded), (self._next, has_next), (self._prev, has_previous)):
            action.setEnabled(on)
        self.icon.setToolTip(f"{short}\n{NAME}" if loaded else NAME)

    def explain_once(self) -> None:
        """The first time the window closes to the tray, say where it went."""
        if not settings.get("window/tray_explained"):
            settings.put("window/tray_explained", True)
            self.icon.showMessage(f"{NAME} is still here",
                                  "It keeps playing from the tray. Right-click its icon to quit.",
                                  self.icon.icon(), 6000)
