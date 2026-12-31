"""What people see of an update: a card at the bottom of the window, and a page with what is new."""

from __future__ import annotations

import re

from PySide6 import QtCore, QtGui, QtWidgets

from .app import NAME, ROOT, VERSION
from .frame import keep_small
from .settings_window import Dialog, button
from .updates import Updates, can_install, open_page
from .widgets import C, ElidedLabel, IconButton, draw_icon, plain, set_role

MOST_NOTES = 14
LONGEST = 500                                # letters in one note
WIDTH = 480                                  # of the page
REST = 340                                   # what the page needs besides the notes, with the desktop's own bars


def notes(text: str) -> tuple[str, list[tuple[str, str]]]:
    """The first lines and the points of release notes, as (title, more). Up to the first heading: after that
    come the downloads. They come from the internet, so they are only ever shown as plain text."""
    def bare(s: str) -> str:
        s = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", s)
        return " ".join(re.sub(r"[*`]", "", s).split())[:LONGEST]

    intro, points = [], []
    for line in text.replace("\r", "").split("\n"):
        if line.startswith("#"):
            break
        if line.startswith(("- ", "* ")):
            points.append(line[2:])
        elif points and line.startswith("  "):
            points[-1] += " " + line.strip()
        elif points and line.strip():
            break                            # a paragraph after the list: how to update, and so on
        elif not points:
            intro.append(line)
    found = []
    for point in points[:MOST_NOTES]:
        m = re.match(r"\*\*(.+?)\*\*(?!\*)\s*(.*)", point, re.S)
        if m and (m[1].endswith(".") or not m[2]):
            found.append((bare(m[1]).rstrip("."), bare(m[2])))
        else:                                # the bold part is the start of a sentence
            found.append(("", bare(point)))
    return bare(" ".join(intro)), found


def notes_here() -> str:
    """The notes of this version. They come with the app."""
    try:
        text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    except OSError:
        return ""
    m = re.search(rf"^## {re.escape(VERSION)}\b.*?\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    return m[1].strip() if m else ""


def size_text(size: int) -> str:
    return f"{size / 1e6:.0f} MB" if size else ""


class Badge(QtWidgets.QWidget):
    """An icon on a round spot in the accent colour."""

    def __init__(self, icon: str = "update", size: int = 38) -> None:
        super().__init__()
        self._icon = icon
        self.setFixedSize(size, size)

    def show_icon(self, icon: str) -> None:
        if icon != self._icon:
            self._icon = icon
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(C["accent"]))
        p.drawEllipse(self.rect())
        side = self.width() * 0.56
        at = (self.width() - side) / 2
        draw_icon(p, self._icon, C["accent_text"], QtCore.QRectF(at, at, side, side), 2.2)


def _bar() -> QtWidgets.QProgressBar:
    bar = QtWidgets.QProgressBar()
    bar.setTextVisible(False)
    bar.setRange(0, 1000)
    return bar


def _fill(bar: QtWidgets.QProgressBar, updates: Updates) -> None:
    bar.setVisible(updates.state == "getting")
    bar.setValue(round(1000 * updates.got / updates.size) if updates.size else 0)


def _so_far(u: Updates) -> str:
    return f"{u.got / 1e6:.0f} of {u.size / 1e6:.0f} MB" if u.size else "Asking GitHub…"


class UpdateCard(QtWidgets.QWidget):
    """The card at the bottom of the window. Not there when there is nothing to say."""

    def __init__(self, updates: Updates, parent=None) -> None:
        super().__init__(parent)
        self.updates = updates
        around = QtWidgets.QHBoxLayout(self)
        around.setContentsMargins(29, 0, 29, 12)              # as wide as the cards above it
        self.card = QtWidgets.QFrame(objectName="update")
        around.addWidget(self.card)
        row = QtWidgets.QHBoxLayout(self.card)
        row.setContentsMargins(14, 10, 12, 10)
        row.setSpacing(12)
        self.badge = Badge()
        row.addWidget(self.badge)
        words = QtWidgets.QVBoxLayout()
        words.setSpacing(2)
        self.title, self.more = ElidedLabel("album"), ElidedLabel("muted")
        self.bar = _bar()
        words.addStretch(1)
        for w in (self.title, self.more, self.bar):
            words.addWidget(w)
        words.addStretch(1)
        row.addLayout(words, 1)
        self.news = button("What's new", "link", lambda: updates.wanted.emit(updates.state != "updated"))
        self.yes = button("", "primary", lambda: self._yes())
        self.no = IconButton("close", "Not now", 30)
        self.no.clicked.connect(lambda: self._no())
        for b in (self.news, self.yes, self.no):
            b.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)    # after a click, Space still plays
            row.addWidget(b)
        self._yes = self._no = lambda: None
        updates.changed.connect(self.show_state)
        self.show_state()

    def show_state(self) -> None:
        u = self.updates
        new = f"{NAME} {u.version}"
        title, more, yes, no = {
            "": ("", "", None, None),
            "found": (f"{new} is here", self._about_it(),
                      ("Update" if can_install() else "Download", u.update), ("Not now", u.hide)),
            "getting": (f"Getting {new}", _so_far(u), None, ("Cancel", u.cancel)),
            "ready": (f"{new} is ready", "The music stops for a moment and goes on where it was.",
                      (f"Restart {NAME}", u.install), ("Later", u.hide)),
            "waiting": (f"{new} is ready", "It starts when your song is saved.", None, ("Cancel", u.cancel)),
            "installing": (f"Installing {new}", f"{NAME} opens again in a moment.", None, None),
            "failed": ("The update didn't work", "Nothing has changed. You can get it from the download page.",
                       ("Open the page", open_page), ("Not now", u.hide)),
            "updated": (f"{NAME} is now {VERSION}", "The update worked.", None, ("Close", u.hide)),
        }[u.state]
        self.title.setText(title)
        self.more.setText(more)
        self.badge.show_icon("tick" if u.state in ("ready", "updated") else "update")
        _fill(self.bar, u)
        self.news.setVisible(u.state in ("found", "updated"))
        self.yes.setVisible(yes is not None)
        self.no.setVisible(no is not None)
        if yes is not None and self.yes.text() != yes[0]:
            self.yes.setText(yes[0])
        if no is not None:
            self.no.set_state("close", no[0])
        self._yes, self._no = (what[1] if what else lambda: None for what in (yes, no))
        self.setVisible(bool(title))

    def _about_it(self) -> str:
        """The first new things, so there is a reason to look."""
        names = [title for title, _ in notes(self.updates.notes)[1] if title][:3]
        return " · ".join(names) or f"You have {VERSION}."


class Head(QtWidgets.QWidget):
    """The top of the page: the version, large, on the theme's colours."""

    def __init__(self, version: str, line: str) -> None:
        super().__init__()
        self.version, self.line = version, line
        self.setFixedSize(WIDTH, 132)
        self.setAccessibleName(f"{NAME} {version}. {line}")

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        fill = QtGui.QLinearGradient(0, 0, self.width(), self.height())
        fill.setColorAt(0, QtGui.QColor(C["accent"]))
        fill.setColorAt(1, QtGui.QColor(C["accent_far"]))
        p.fillRect(self.rect(), fill)
        p.setPen(QtGui.QColor(C["accent_text"]))
        font = QtGui.QFont(self.font())
        for text, size, top, high in ((NAME, 15, 18, 22), (self.version, 44, 36, 54), (self.line, 13, 94, 22)):
            font.setPixelSize(size)
            p.setFont(font)
            p.drawText(QtCore.QRect(28, top, self.width() - 56, high),
                       QtCore.Qt.AlignmentFlag.AlignLeft | QtCore.Qt.AlignmentFlag.AlignVCenter, text)


class UpdateDialog(Dialog):
    """What is new. new: in the version that is out; otherwise in this one."""

    def __init__(self, parent, updates: Updates, new: bool) -> None:
        super().__init__(parent)
        self.updates, self._new = updates, new
        self.setWindowTitle("New version" if new else "What's new")
        lay = QtWidgets.QVBoxLayout(self)
        keep_small(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        version = updates.version if new else VERSION
        size = size_text(updates.installer) if new and can_install() else ""
        lay.addWidget(Head(version, (f"You have {VERSION}" + (f"  ·  {size} to download" if size else "")) if new
                           else "This is the version you have"))
        lay.addWidget(self._notes(*notes(updates.notes if new else notes_here())), 1)

        low = QtWidgets.QVBoxLayout()
        low.setContentsMargins(28, 10, 28, 20)
        low.setSpacing(10)
        self.now = plain(role="muted")
        self.now.setWordWrap(True)
        self.now.setFixedWidth(WIDTH - 2 * 28)                  # a long line must not widen the page
        self.bar = _bar()
        low.addWidget(self.now)
        low.addWidget(self.bar)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(18)
        self.skip = button("Skip this version", "link", self._skip)
        self.later = button("Later", "link", self.reject)
        self.yes = button("", "primary", lambda: self._yes())
        row.addWidget(self.skip)
        row.addStretch(1)
        row.addWidget(self.later)
        row.addWidget(self.yes)
        low.addLayout(row)
        lay.addLayout(low)
        self._yes = self.accept
        updates.changed.connect(self.show_state)
        self.show_state()
        self.dress()
        self.yes.setFocus()

    def _notes(self, intro: str, points: list[tuple[str, str]]) -> QtWidgets.QWidget:
        page = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(page)
        lay.setContentsMargins(28, 20, 28, 8)
        lay.setSpacing(14)
        if intro or not points:
            words = plain(intro or "The notes are on the download page.", role="muted")
            words.setWordWrap(True)
            lay.addWidget(words)
        for title, more in points:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(Badge("tick", 20), 0, QtCore.Qt.AlignmentFlag.AlignTop)
            words = QtWidgets.QVBoxLayout()
            words.setSpacing(2)
            for text, role in ((title, None), (more, "muted")):
                if text:
                    label = plain(text, role=role)
                    label.setWordWrap(True)
                    words.addWidget(label)
            row.addLayout(words, 1)
            lay.addLayout(row)
        lay.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        scroll.setWidget(page)
        page.setAutoFillBackground(False)                       # setWidget turns it on
        scroll.viewport().setAutoFillBackground(False)
        room = self.screen().availableGeometry().height() - REST            # a low screen: scroll more
        scroll.setFixedSize(WIDTH, max(90, min(340, room, page.heightForWidth(WIDTH))))
        return scroll

    def _skip(self) -> None:
        self.updates.skip()
        self.reject()

    def show_state(self) -> None:
        u = self.updates
        if not self._new:
            now, yes = "", ("Done", self.accept)
        else:
            now, yes = {
                "getting": (_so_far(u), None),
                "ready": ("Ready. The music stops for a moment and goes on where it was.",
                          (f"Restart {NAME}", u.install)),
                "waiting": ("It starts when your song is saved.", None),
                "installing": (f"Installing. {NAME} opens again in a moment.", None),
                "failed": ("The update didn't work. Nothing has changed.", ("Open the page", open_page)),
            }.get(u.state, ("", ("Update now" if can_install() else "Download", u.update)))
        self.now.setText(now)
        self.now.setVisible(bool(now))
        _fill(self.bar, u)
        self.bar.setVisible(self._new and u.state == "getting")
        self.skip.setVisible(self._new and u.state in ("", "found"))
        self.later.setVisible(self._new and u.state != "installing")
        self.later.setText("Hide" if u.state == "getting" else "Later")
        self.yes.setVisible(yes is not None)
        if yes is not None:
            self.yes.setText(yes[0])
            self._yes = yes[1]
