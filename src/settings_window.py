"""Settings, and the small window for making a theme.

SCREEN CONTRACT
- JOB: make the app look the way you like.
- SEE FIRST: the themes, as small pictures of themselves. One click and the whole app wears it.
- BELOW: light or dark; what songs without a cover show; whether music goes on when the window is closed; news of new versions.
- ON TAP: make your own theme from three colours, or open the folder where themes are kept.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from . import scenes, settings, themes
from .app import NAME, VERSION
from .audio_io import pretty_dir
from .frame import keep_small, title_bar_dark
from .themes import Theme
from .updates import Updates, newer
from .widgets import C, ElidedLabel, Emblem, FlowLayout, Toggle, current_style, plain, run, set_role, tip

HAND = QtCore.Qt.CursorShape.PointingHandCursor


def button(text: str, kind: str, fn) -> QtWidgets.QPushButton:
    b = set_role(QtWidgets.QPushButton(text), "kind", kind)
    b.setCursor(HAND)
    b.setAutoDefault(False)
    b.clicked.connect(lambda _checked=False: fn())
    return b


class Swatch(QtWidgets.QAbstractButton):
    """A theme as a tiny picture of the app, with its name below."""

    def __init__(self, theme: Theme, light: bool) -> None:
        super().__init__()
        self.theme, self.colors = theme, theme.palette(light)
        self._scene: QtGui.QPixmap | None = None                 # the moving background, small and still
        if self.colors["scene"]:
            size = QtCore.QSize(424, 240)
            self._scene = QtGui.QPixmap.fromImage(scenes.preview(self.colors["scene"], size, self.colors))
        self.setCheckable(True)
        self.setFixedSize(112, 92)
        self.setCursor(HAND)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.TabFocus)
        self.setAccessibleName(f"Theme {theme.name}")
        tip(self, theme.name)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        c, box = self.colors, QtCore.QRectF(3, 3, self.width() - 6, 60)
        if self.isChecked() or self.hasFocus():
            p.setPen(QtGui.QPen(QtGui.QColor(C["accent"] if self.isChecked() else C["muted"]), 2))
            p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(box.adjusted(-2, -2, 2, 2), 14, 14)
        ground = QtGui.QLinearGradient(box.topLeft(), box.bottomLeft())
        ground.setColorAt(0, QtGui.QColor(c["canvas_top"]))
        ground.setColorAt(1, QtGui.QColor(c["canvas_low"]))
        p.setPen(QtGui.QPen(QtGui.QColor(C["line"]), 1))
        p.setBrush(ground)
        p.drawRoundedRect(box, 12, 12)
        if self._scene is not None:
            brush = QtGui.QBrush(self._scene)
            k = box.width() / self._scene.width()
            brush.setTransform(QtGui.QTransform(k, 0, 0, k, box.x(), box.y()))
            p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
            p.setBrush(brush)
            p.drawRoundedRect(box, 12, 12)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        if self._scene is None:                      # with one, the picture says more than a card
            p.setBrush(QtGui.QColor(c["hero_top"]))
            p.drawRoundedRect(box.adjusted(8, 8, -8, -8), 8, 8)
        wave = QtGui.QLinearGradient(box.left() + 18, 0, box.right() - 18, 0)
        wave.setColorAt(0, QtGui.QColor(c["accent_far"]))
        wave.setColorAt(1, QtGui.QColor(c["accent"]))
        p.setBrush(wave)
        step = (box.width() - 40) / (len(Emblem.HEIGHTS) - 1)
        for i, v in enumerate(Emblem.HEIGHTS):
            h = 28 * v
            p.drawRoundedRect(QtCore.QRectF(box.left() + 18 + i * step, box.center().y() - h / 2, 3.4, h), 1.7, 1.7)
        p.setPen(QtGui.QColor(C["text"] if self.isChecked() or self.underMouse() else C["muted"]))
        name = p.fontMetrics().elidedText(self.theme.name, QtCore.Qt.TextElideMode.ElideRight, self.width() - 4)
        p.drawText(QtCore.QRect(0, 68, self.width(), 22), QtCore.Qt.AlignmentFlag.AlignCenter, name)

    def enterEvent(self, event) -> None:  # noqa: N802
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self.update()


class Dialog(QtWidgets.QDialog):
    """A dialog in the app's colours, that changes with them."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        # The window hears this first, so the app's colours are the new ones by then.
        QtGui.QGuiApplication.styleHints().colorSchemeChanged.connect(self._system_changed)

    def _system_changed(self) -> None:
        """The computer went from light to dark or back."""
        if not settings.theme_name():
            self.recolor()

    def recolor(self) -> None:
        self.dress()

    def dress(self) -> None:
        self.setStyleSheet(current_style())
        title_bar_dark(self, not C["light"])
        for w in self.findChildren(QtWidgets.QWidget):
            w.update()

    def keyPressEvent(self, e) -> None:  # noqa: N802
        """Enter presses the button that has the focus. Qt would press the main one instead."""
        focus = self.focusWidget()
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter) and isinstance(focus, QtWidgets.QAbstractButton):
            if not e.isAutoRepeat():
                focus.click()
            return
        super().keyPressEvent(e)


class SettingsDialog(Dialog):
    """wear(theme) shows a theme on the whole app at once; keep(theme) also remembers it."""

    def __init__(self, parent, current: Callable[[], Theme], wear: Callable[[Theme], None],
                 keep: Callable[[Theme], None], set_mode: Callable[[str], None], about: Callable[[], None],
                 stay: Callable[[bool], None] | None, updates: Updates,
                 pictures: Callable[[], None] = lambda: None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._current, self._wear, self._keep, self._set_mode = current, wear, keep, set_mode
        lay = QtWidgets.QVBoxLayout(self)
        keep_small(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(8)

        lay.addWidget(set_role(QtWidgets.QLabel("Theme"), "role", "album"))
        self._holder = QtWidgets.QWidget()
        self._grid = QtWidgets.QGridLayout(self._holder)
        self._grid.setContentsMargins(0, 4, 0, 0)
        self._grid.setHorizontalSpacing(12)
        self._grid.setVerticalSpacing(8)
        self._scroll = QtWidgets.QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setFocusPolicy(QtCore.Qt.FocusPolicy.NoFocus)
        self._scroll.setWidget(self._holder)
        self._holder.setAutoFillBackground(False)
        self._scroll.viewport().setAutoFillBackground(False)
        self._scroll.setFixedWidth(4 * 112 + 3 * 12 + 12)
        lay.addWidget(self._scroll)
        self.wrong = plain(role="error")
        self.wrong.setWordWrap(True)
        lay.addWidget(self.wrong)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(18)
        self.make_btn = button("Make your own", "link", self._make)
        row.addWidget(self.make_btn)
        self.edit_btn = button("Edit", "link", self._edit)
        self.delete_btn = button("Delete", "link", self._delete)
        row.addWidget(self.edit_btn)
        row.addWidget(self.delete_btn)
        row.addStretch(1)
        folder = button("Themes folder", "link", self._open_folder)
        folder.setToolTip("Put a theme file from someone else in here to use it")
        row.addWidget(folder)
        lay.addLayout(row)

        lay.addSpacing(12)
        lay.addWidget(set_role(QtWidgets.QLabel("Light or dark"), "role", "album"))
        modes = QtWidgets.QWidget()
        flow = FlowLayout(modes)
        self.mode_btns = {}
        group = QtWidgets.QButtonGroup(self)
        for mode, text in (("", "Like my computer"), ("light", "Light"), ("dark", "Dark")):
            b = button(text, "chip", lambda m=mode: self._mode(m))
            b.setCheckable(True)
            group.addButton(b)
            flow.addWidget(b)
            self.mode_btns[mode] = b
        self.mode_btns.get(settings.theme_name(), self.mode_btns[""]).setChecked(True)
        lay.addWidget(modes)

        lay.addSpacing(12)
        lay.addWidget(set_role(QtWidgets.QLabel("Songs without a cover"), "role", "album"))
        shown = QtWidgets.QHBoxLayout()
        shown.setSpacing(18)
        self.pictures = ElidedLabel("muted")
        shown.addWidget(self.pictures, 1)
        self.no_pictures = button("Back to the snail", "link", lambda: self._use_pictures(""))
        shown.addWidget(self.no_pictures)
        shown.addWidget(button("Choose a folder", "", self._choose_pictures))
        lay.addLayout(shown)
        self.change = Toggle("Another picture every minute")
        self.change.setChecked(settings.get("art/change"))
        self.change.toggled.connect(lambda on: settings.put("art/change", on))
        lay.addWidget(self.change)
        self._new_pictures = pictures
        self._show_pictures()

        if stay is not None:
            lay.addSpacing(12)
            self.stay = Toggle("Keep playing when the window is closed")
            self.stay.setChecked(settings.get("window/close_to_tray"))
            self.stay.toggled.connect(stay)
            lay.addWidget(self.stay)
        self._updates = updates
        lay.addSpacing(4 if stay is not None else 12)
        news = QtWidgets.QHBoxLayout()
        self.tell = Toggle("Look for new versions")
        self.tell.setChecked(updates.on)
        self.tell.setToolTip("Asks GitHub once a day. Nothing about you or your music is sent.")
        self.tell.toggled.connect(updates.set_on)
        news.addWidget(self.tell)
        news.addStretch(1)
        lay.addLayout(news)
        news = QtWidgets.QHBoxLayout()
        self.version = plain(role="muted")
        news.addWidget(self.version)
        news.addStretch(1)
        self.check_btn = button("", "", self._check)
        news.addWidget(self.check_btn)
        lay.addLayout(news)
        self._say("new" if newer(updates.version) else "")
        updates.looked.connect(self._looked)
        lay.addSpacing(10)
        last = QtWidgets.QHBoxLayout()
        last.setSpacing(18)
        last.addWidget(button("About Sloreba", "link", about))
        last.addWidget(button("What's new", "link", lambda: self._news(False)))
        last.addStretch(1)
        done = QtWidgets.QPushButton("Done")
        done.setCursor(HAND)
        done.setDefault(True)
        done.clicked.connect(self.accept)
        last.addWidget(done)
        lay.addLayout(last)
        self.swatches: list[Swatch] = []
        self.fill()
        self.dress()
        done.setFocus()

    # --- pictures ------------------------------------------------------------------------------
    def _show_pictures(self) -> None:
        folder = settings.get("art/folder")
        self.pictures.setText(f"Pictures from {pretty_dir(Path(folder))}" if folder else "The snail")
        self.no_pictures.setVisible(bool(folder))
        self.change.setVisible(bool(folder))

    def _choose_pictures(self) -> None:
        start = settings.get("art/folder") or QtCore.QStandardPaths.writableLocation(
            QtCore.QStandardPaths.StandardLocation.PicturesLocation)
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "A folder with pictures", start)
        if folder:
            self._use_pictures(folder)

    def _use_pictures(self, folder: str) -> None:
        settings.put("art/folder", folder)
        self._show_pictures()
        self._new_pictures()

    def _check(self) -> None:
        if self._answer == "new":
            self._news(True)
            return
        self.check_btn.setEnabled(False)
        self.check_btn.setText("Checking…")
        self._updates.check_now()

    def _news(self, new: bool) -> None:
        """What is new. In place of this window, not on top of it."""
        self.accept()
        self._updates.wanted.emit(new)

    def _looked(self, answer: str) -> None:
        self.check_btn.setEnabled(True)
        self._say(answer)
        if answer == "new" and self.isVisible():             # asked for: show it at once
            self._news(True)

    def _say(self, answer: str) -> None:
        """Where it stands. A new version must not look like just another line of text."""
        self._answer = answer
        text, role, what = {
            "": (f"You have {NAME} {VERSION}", "muted", "Check now"),
            "same": (f"✓  {VERSION} is the newest version", "good", "Check again"),
            "new": (f"{NAME} {self._updates.version} is here", "good", "See what's new"),
            "busy": ("The new version is on its way", "good", "Check again"),
            "failed": ("GitHub didn't answer. Are you online?", "error", "Try again"),
        }[answer]
        self.version.setText(text)
        self.check_btn.setText(what)
        set_role(self.version, "role", role)
        set_role(self.check_btn, "kind", "primary" if answer == "new" else "")
        for w in (self.version, self.check_btn):             # the style looks at these only once by itself
            w.style().unpolish(w)
            w.style().polish(w)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        QtCore.QTimer.singleShot(0, self, self._show_current)

    def _show_current(self) -> None:
        for s in self.swatches:
            if s.isChecked():
                self._scroll.ensureWidgetVisible(s, 0, 16)

    # --- the themes --------------------------------------------------------------------------
    def fill(self) -> None:
        """Every theme there is now. Your own come after the included ones."""
        focused = next((s.theme.id for s in self.swatches if s is self.focusWidget()), None)
        while self._grid.count():
            self._grid.takeAt(0).widget().deleteLater()
        self._seen = mine, wrong = themes.own()
        now = self._current()
        fresh = next((t for t in mine if t.id == now.id), now)
        if fresh != now:                                     # its file was changed by hand: wear that
            self._keep(fresh)
            self.dress()
            now = fresh
        self.swatches = [Swatch(t, C["light"]) for t in (*themes.included(), *mine)]
        for i, s in enumerate(self.swatches):
            s.setChecked(s.theme.id == now.id)
            s.clicked.connect(lambda _checked=False, t=s.theme: self._pick(t))
            self._grid.addWidget(s, i // 4, i % 4)
            self.setTabOrder(self.swatches[i - 1] if i else self._scroll, s)
            if s.theme.id == focused:
                s.show()                                     # what isn't shown yet can't take it
                s.setFocus()
        self._grid.setColumnStretch(4, 1)
        rows = -(-len(self.swatches) // 4)
        self._holder.setMinimumHeight(rows * 100)
        most = 3 if self.screen().availableGeometry().height() > 860 else 2
        self._scroll.setFixedHeight(min(rows, most) * 100 + 4)       # more than that: scroll
        self.wrong.setText("\n".join(wrong[:3]))
        self.wrong.setVisible(bool(wrong))
        self.edit_btn.setVisible(now.path is not None)
        self.delete_btn.setVisible(now.path is not None)

    def _pick(self, theme: Theme) -> None:
        self._keep(theme)
        self.dress()
        self.fill()

    def _mode(self, mode: str) -> None:
        self._set_mode(mode)
        self.dress()
        self.fill()

    def _make(self) -> None:
        self._change(ThemeEditor(self, self._current(), True, self._try))

    def _edit(self) -> None:
        self._change(ThemeEditor(self, self._current(), False, self._try))

    def _try(self, theme: Theme) -> None:
        self._wear(theme)
        self.dress()

    def _change(self, editor: ThemeEditor) -> None:
        before = self._current()
        self._pick(editor.saved if run(editor) and editor.saved is not None else before)

    def recolor(self) -> None:
        self.dress()
        self.fill()

    def _delete(self) -> None:
        theme = self._current()
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "Delete theme", "",
                                    QtWidgets.QMessageBox.StandardButton.Cancel, self)
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setText(f"Delete the theme “{theme.name}”?")
        yes = box.addButton("Delete", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        title_bar_dark(box, not C["light"])
        run(box)
        if box.clickedButton() is not yes:
            return
        if QtCore.QFile.moveToTrash(str(theme.path)) or not theme.path.exists():
            self._pick(themes.find(themes.DEFAULT))
        else:
            self.wrong.setText(f"{themes.short(theme.path.name)} couldn't be deleted. Remove it in the themes folder.")
            self.wrong.show()

    def _open_folder(self) -> None:
        folder = themes.own_folder()
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(folder)))

    def changeEvent(self, event) -> None:  # noqa: N802
        super().changeEvent(event)
        if event.type() == QtCore.QEvent.Type.ActivationChange and self.isActiveWindow() and self.isVisible():
            if themes.own() != self._seen:                   # back from the themes folder
                self.fill()


class ColorButton(QtWidgets.QAbstractButton):
    """A round spot of colour. Click it to choose another."""

    picked = QtCore.Signal(str)              # while choosing, so the app can follow along
    settled = QtCore.Signal(bool)            # False: the choice was cancelled

    def __init__(self, name: str) -> None:
        super().__init__()
        self.color = "#000000"
        self.setFixedSize(44, 44)
        self.setCursor(HAND)
        self.setAccessibleName(name)
        self.clicked.connect(self._choose)

    def set_color(self, color: str) -> None:
        self.color = color
        self.update()

    def _choose(self) -> None:
        chosen = QtWidgets.QColorDialog(QtGui.QColor(self.color), self.window())
        chosen.setWindowTitle(self.accessibleName())
        chosen.currentColorChanged.connect(lambda c: self._take(c.name()))      # the app follows along
        title_bar_dark(chosen, not C["light"])
        before = self.color
        ok = bool(run(chosen))
        if not ok:
            self.set_color(before)
        self.settled.emit(ok)

    def _take(self, color: str) -> None:
        self.set_color(color.upper())
        self.picked.emit(self.color)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor(C["accent"] if self.hasFocus() else C["muted"]), 2))
        p.setBrush(QtGui.QColor(self.color))
        p.drawEllipse(self.rect().adjusted(3, 3, -3, -3))


class ThemeEditor(Dialog):
    """Three colours and a name. The app wears the theme while you make it."""

    PARTS = (("accent", "Main colour"), ("accent2", "Second colour"), ("background", "Background"))

    def __init__(self, parent, start: Theme, new: bool, wear: Callable[[Theme], None]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Your theme")
        self.saved: Theme | None = None
        self._path = None if new else start.path
        self._wear = wear
        # Someone may have set more in their file by hand, for dark or light alone too. That stays, but
        # a colour picked here goes for both.
        plain_colors = {k: v for k, v in start.colors.items() if k not in ("dark", "light")}
        self._start = self._spots(Theme(start.id, "", plain_colors), False) if new else start.colors
        self._picked: dict[str, str] = {}
        self._settled: dict[str, str] = {}

        lay = QtWidgets.QVBoxLayout(self)
        keep_small(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(14)
        self.name = QtWidgets.QLineEdit("" if new else start.name)
        self.name.setPlaceholderText("Name of your theme")
        self.name.setMaxLength(40)
        self.name.setMinimumWidth(300)
        lay.addWidget(self.name)
        row = QtWidgets.QHBoxLayout()
        self.spots = {}
        for key, text in self.PARTS:
            part = QtWidgets.QVBoxLayout()
            spot = self.spots[key] = ColorButton(text)
            spot.picked.connect(lambda color, k=key: self._set(k, color))
            spot.settled.connect(self._settle)
            part.addWidget(spot, 0, QtCore.Qt.AlignmentFlag.AlignCenter)
            part.addWidget(set_role(QtWidgets.QLabel(text), "role", "muted"), 0, QtCore.Qt.AlignmentFlag.AlignCenter)
            row.addLayout(part, 1)
        lay.addLayout(row)
        hint = set_role(QtWidgets.QLabel("Works in light and dark. Text always stays readable."), "role", "muted")
        hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(hint)
        self.problem = plain(role="error")
        self.problem.setWordWrap(True)
        self.problem.hide()
        lay.addWidget(self.problem)
        last = QtWidgets.QHBoxLayout()
        last.addStretch(1)
        last.addWidget(button("Cancel", "", self.reject))
        self.save_btn = button("Save theme", "primary", self._save)
        self.save_btn.setDefault(True)
        last.addWidget(self.save_btn)
        lay.addLayout(last)
        self._show()

    def _all(self) -> dict:
        out = self._start | self._picked
        for mode in ("dark", "light"):
            if mode in out:
                out[mode] = {k: v for k, v in out[mode].items() if k not in self._picked}
        return {k: v for k, v in out.items() if v}

    def _set(self, key: str, color: str) -> None:
        self._picked[key] = color
        self._show()

    def _settle(self, ok: bool) -> None:
        if ok:
            self._settled = dict(self._picked)
        else:
            self._picked = dict(self._settled)
            self._show()

    def recolor(self) -> None:
        self._show()

    def _show(self) -> None:
        trying = Theme("trying", "", self._all())
        self._wear(trying)
        self.dress()
        for key, color in self._spots(trying, C["light"]).items():      # one can follow from another
            self.spots[key].set_color(color)

    @staticmethod
    def _spots(theme: Theme, light: bool) -> dict[str, str]:
        """The three colours as this theme has them, also where its file leaves them out."""
        c = theme.colors | theme.colors.get("light" if light else "dark", {})
        return {"accent": c["accent"], "accent2": c.get("accent2", c["accent"]),
                "background": c.get("background") or theme.palette(False)["canvas_top"]}

    def _save(self) -> None:
        try:
            self.saved = themes.save(self.name.text(), self._all(), self._path)
        except (OSError, ValueError) as exc:
            self.problem.setText(f"The theme couldn't be saved. {exc}")
            self.problem.show()
            return
        self.accept()
