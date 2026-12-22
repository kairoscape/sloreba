"""Settings, and the small window for making a theme.

SCREEN CONTRACT
- JOB: make the app look the way you like.
- SEE FIRST: the themes, as small pictures of themselves. One click and the whole app wears it.
- BELOW: light or dark; whether music goes on when the window is closed.
- ON TAP: make your own theme from three colours, or open the folder where themes are kept.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6 import QtCore, QtGui, QtWidgets

from . import settings, themes
from .frame import title_bar_dark
from .themes import Theme
from .widgets import C, Emblem, FlowLayout, Toggle, current_style, plain, set_role, tip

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
        p.setPen(QtCore.Qt.PenStyle.NoPen)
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

    def keyPressEvent(self, e) -> None:  # noqa: N802
        if e.key() in (QtCore.Qt.Key.Key_Return, QtCore.Qt.Key.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(e)


class Dialog(QtWidgets.QDialog):
    """A dialog in the app's colours, that changes with them."""

    def dress(self) -> None:
        self.setStyleSheet(current_style())
        title_bar_dark(self, not C["light"])
        for w in self.findChildren(QtWidgets.QWidget):
            w.update()


class SettingsDialog(Dialog):
    """wear(theme) shows a theme on the whole app at once; keep(theme) also remembers it."""

    def __init__(self, parent, current: Callable[[], Theme], wear: Callable[[Theme], None],
                 keep: Callable[[Theme], None], set_mode: Callable[[str], None], about: Callable[[], None],
                 stay: Callable[[bool], None] | None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self._current, self._wear, self._keep, self._set_mode = current, wear, keep, set_mode
        lay = QtWidgets.QVBoxLayout(self)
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
        row.addWidget(button("Make your own", "link", self._make))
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

        if stay is not None:
            lay.addSpacing(12)
            self.stay = Toggle("Keep playing when the window is closed")
            self.stay.setChecked(settings.get("window/close_to_tray"))
            self.stay.toggled.connect(stay)
            lay.addWidget(self.stay)
        lay.addSpacing(10)
        last = QtWidgets.QHBoxLayout()
        last.addWidget(button("About Sloreba", "link", about))
        last.addStretch(1)
        done = QtWidgets.QPushButton("Done")
        done.setCursor(HAND)
        done.setDefault(True)
        done.clicked.connect(self.accept)
        last.addWidget(done)
        lay.addLayout(last)
        self.fill()
        self.dress()

    # --- the themes --------------------------------------------------------------------------
    def fill(self) -> None:
        """Every theme there is now. Your own come after the included ones."""
        while self._grid.count():
            self._grid.takeAt(0).widget().deleteLater()
        mine, wrong = themes.own()
        now = self._current()
        self.swatches = [Swatch(t, C["light"]) for t in (*themes.included(), *mine)]
        for i, s in enumerate(self.swatches):
            s.setChecked(s.theme.id == now.id)
            s.clicked.connect(lambda _checked=False, t=s.theme: self._pick(t))
            self._grid.addWidget(s, i // 4, i % 4)
        self._grid.setColumnStretch(4, 1)
        rows = -(-len(self.swatches) // 4)
        self._holder.setMinimumHeight(rows * 100)
        self._scroll.setFixedHeight(min(rows, 3) * 100 + 4)          # more than three rows: scroll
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
        self._pick(editor.saved if editor.exec() and editor.saved is not None else before)

    def _delete(self) -> None:
        theme = self._current()
        box = QtWidgets.QMessageBox(QtWidgets.QMessageBox.Icon.Question, "Delete theme", "",
                                    QtWidgets.QMessageBox.StandardButton.Cancel, self)
        box.setTextFormat(QtCore.Qt.TextFormat.PlainText)
        box.setText(f"Delete the theme “{theme.name}”?")
        yes = box.addButton("Delete", QtWidgets.QMessageBox.ButtonRole.DestructiveRole)
        title_bar_dark(box, not C["light"])
        box.exec()
        if box.clickedButton() is not yes:
            return
        if QtCore.QFile.moveToTrash(str(theme.path)) or not theme.path.exists():
            self._pick(themes.find(themes.DEFAULT))
        else:
            self.wrong.setText(f"{theme.path.name} couldn't be deleted. Remove it in the themes folder.")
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
            known = {s.theme.id: s.theme.colors for s in self.swatches if s.theme.path}
            if known != {t.id: t.colors for t in themes.own()[0]}:   # back from the themes folder
                self.fill()


class ColorButton(QtWidgets.QAbstractButton):
    """A round spot of colour. Click it to choose another."""

    picked = QtCore.Signal(str)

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
        if not chosen.exec():
            self._take(before)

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
        c = start.colors
        self.colors = {"accent": c["accent"], "accent2": c.get("accent2", c["accent"]),
                       "background": c.get("background", start.palette(False)["canvas_top"])}
        # Fine-tuning someone wrote in their file stays, except where these three now decide.
        self._rest = {} if new else {k: v for k, v in c.items() if k not in self.colors}
        for mode in ("dark", "light"):
            if mode in self._rest:
                self._rest[mode] = {k: v for k, v in self._rest[mode].items() if k not in self.colors}

        lay = QtWidgets.QVBoxLayout(self)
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
            spot.set_color(self.colors[key])
            spot.picked.connect(lambda color, k=key: self._set(k, color))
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
        return self.colors | self._rest

    def _set(self, key: str, color: str) -> None:
        self.colors[key] = color
        self._show()

    def _show(self) -> None:
        self._wear(Theme("trying", "", self._all()))
        self.dress()

    def _save(self) -> None:
        try:
            self.saved = themes.save(self.name.text(), self._all(), self._path)
        except (OSError, ValueError) as exc:
            self.problem.setText(f"The theme couldn't be saved. {exc}")
            self.problem.show()
            return
        self.accept()
