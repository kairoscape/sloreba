"""Themes: readable whatever the colours, files from anyone, and the Settings window."""

from __future__ import annotations

import colorsys
import json
import random
import unittest
from unittest import mock

from PySide6 import QtCore, QtGui, QtTest, QtWidgets

from src import desktop, settings, themes
from src.settings_window import SettingsDialog, ThemeEditor
from src.themes import Theme, ThemeError, contrast, find, included, own, own_folder, parse, save
from src.widgets import C

from .fakes import Sandbox, app, pump, song
from .test_glass import plain


def rgb(color: str) -> tuple:
    return QtGui.QColor(color).getRgbF()[:3]


def over(top: str, below, alpha: float | None = None) -> tuple:
    c = QtGui.QColor(top)
    alpha = c.alphaF() if alpha is None else alpha
    return tuple(b * (1 - alpha) + t * alpha for t, b in zip(c.getRgbF(), below))


class ColorsTest(unittest.TestCase):
    def check(self, theme: Theme, desktops: list, light: bool):
        c = theme.palette(light)
        for below in desktops:
            for canvas in ("canvas_top", "canvas_low"):
                window = over(c[canvas], below, c["tint"])
                for key, surface, least in (
                        ("muted", window, 3.0), ("text", over(c["side"], window), 7.0),
                        ("muted", over(c["side"], window), 4.5), ("muted", over(c["panel"], window), 4.5),
                        ("accent", over(c["panel"], window), 4.5), ("error", over(c["hero_top"], window), 4.5),
                        ("muted", over(c["hero_top"], window), 4.5), ("text", rgb(c["bg"]), 7.0),
                        ("accent", rgb(c["bg"]), 4.5), ("text", rgb(c["menu"]), 7.0), ("accent_text", rgb(c["accent"]), 4.5),
                        ("play_ink", rgb(c["play"]), 4.5)):
                    got = contrast(rgb(c[key]), surface)
                    if got < least:
                        self.fail(f"{theme.name} {theme.colors} light={light}: {key} {got:.2f} < {least} over {below}")

    def desktops(self, light: bool) -> list:
        app()
        images = [desktop.behind_glass(desktop.blurred(plain(color)), light)
                  for color in ("#ffffff", "#000000", "#ffe000", "#ff0000", "#0000ff", "#00ff00")]
        return [i.pixelColor(i.width() // 2, i.height() // 2).getRgbF()[:3] for i in images]

    def test_included_themes_are_readable_over_any_desktop(self):
        self.assertEqual(included()[0].id, themes.DEFAULT)
        self.assertGreaterEqual(len(included()), 6)
        for light in (False, True):
            desktops = self.desktops(light)
            for theme in included():
                self.check(theme, desktops, light)

    def test_so_is_anything_people_come_up_with(self):
        luck = random.Random(4)
        color = lambda: "#%06X" % luck.randrange(1 << 24)  # noqa: E731
        made = [{"accent": a, "accent2": b, "background": c} for a, b, c in (
            ("#000000", "#000000", "#FFFFFF"), ("#FFFFFF", "#FFFFFF", "#000000"), ("#FFFF00", "#0000FF", "#FF0000"),
            ("#808080", "#808080", "#808080"), *((color(), color(), color()) for _ in range(25)))]
        made += [{"accent": color(), "light": {"background": color(), "side": color(), "text": color(), "muted": color()},
                  "dark": {"background": color(), "card": color(), "panel": color(), "text": color(), "accent_text": color()}}
                 for _ in range(10)]
        for light in (False, True):
            desktops = self.desktops(light)[:2]
            for colors in made:
                self.check(Theme("x", "x", colors), desktops, light)

    def test_dark_stays_dark_and_light_stays_light(self):
        for background in ("#FFFFFF", "#000000", "#FF3300"):
            t = Theme("x", "x", {"accent": "#38BDF8", "background": background})
            lightness = [colorsys.rgb_to_hls(*rgb(t.palette(light)["canvas_top"]))[1] for light in (False, True)]
            self.assertLess(lightness[0], 0.15)
            self.assertGreater(lightness[1], 0.85)


class FilesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)

    def put(self, name: str, text) -> None:
        own_folder().mkdir(parents=True, exist_ok=True)
        data = text if isinstance(text, bytes) else (text if isinstance(text, str) else json.dumps(text)).encode()
        (own_folder() / name).write_bytes(data)

    def test_one_colour_is_enough(self):
        self.put("sea.json", {"accent": "#2dd4bf"})
        mine, wrong = own()
        self.assertEqual(([t.name for t in mine], wrong), (["sea"], []))
        self.assertTrue(mine[0].palette(True)["light"])

    def test_broken_files_are_named_and_harm_nothing(self):
        self.put("good.json", '\ufeff{"name": "Good", "accent": "#123456", "surprise": [1]}')
        for name, text in {
            "a.json": "{", "b.json": "[]", "c.json": '{"name": "x"}', "d.json": '{"accent": "red"}',
            "e.json": '{"accent": "#12345"}', "f.json": '{"accent": "#123456; } * { color: red"}',
            "g.json": b"\xff\xfe\x00", "h.json": '{"accent": "#123456", "dark": 3}', "i.json": "[" * 60000,
            "j.json": '{"accent": "#123456", "name": 5}', "k.json": " " * (themes.LARGEST + 5), "l.json": "",
            "m.json": '{"accent": "#123456\\n"}',
        }.items():
            self.put(name, text)
        mine, wrong = own()
        self.assertEqual([t.name for t in mine], ["Good"])
        self.assertEqual([w[:7] for w in wrong], [f"{x}.json:" for x in "abcdefghijklm"])

    def test_a_name_is_only_a_name(self):
        name, _ = parse(json.dumps({"accent": "#123456", "name": "<b>Hi</b>\n\u202e there " + "x" * 99}))
        self.assertTrue(name.startswith("<b>Hi</b> there"))
        self.assertEqual(len(name), 40)
        self.put("n.json", {"accent": "#123456", "name": "<b>Hi</b>"})
        w = self.box.window()
        d = SettingsDialog(w, lambda: w.theme, w._apply_theme, w._keep_theme, w._set_mode, lambda: None, None, w.updates)
        self.assertIn("&lt;b&gt;", d.swatches[-1].toolTip())

    def test_save_edit_and_find_again(self):
        colors = {"accent": "#38BDF8", "dark": {"card": "#101010"}}
        one, two = save("  Late   Night ", colors), save("Late Night", colors)
        self.assertEqual((one.name, one.path.name, two.path.name),
                         ("Late Night", "late-night-theme.json", "late-night-theme-2.json"))
        self.assertEqual(find(one.id), one)
        changed = save("Later", colors | {"accent": "#FF0000"}, one.path)
        self.assertEqual((changed.path, find(one.id).colors["accent"]), (one.path, "#FF0000"))
        self.assertEqual(save("夜", colors).name, "夜")
        self.assertEqual(save("con", colors).path.name, "con-theme.json")
        with self.assertRaises(ThemeError):
            save("x", {"accent": "blue"})

    def test_missing_or_odd_choices_give_the_default(self):
        for id in ("", "gone", "own/gone", "own/", "own/../../Sloreba", "own/..\\x", "own/C:\\x"):
            self.assertEqual(find(id).id, themes.DEFAULT, id)


class SettingsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)
        self.w = self.box.window()
        w = self.w
        self.d = SettingsDialog(w, lambda: w.theme, w._apply_theme, w._keep_theme, w._set_mode, w._about, None, w.updates)
        self.addCleanup(self.d.deleteLater)

    def test_one_click_changes_the_app_and_it_stays(self):
        next(s for s in self.d.swatches if s.theme.id == "amber").click()
        self.assertIn(C["accent"], self.w.styleSheet())
        self.assertEqual(settings.get("look/colours"), "amber")
        self.assertEqual([s.theme.id for s in self.d.swatches if s.isChecked()], ["amber"])
        self.assertEqual(self.box.window().theme.id, "amber")

    def test_light_and_dark_keep_the_theme(self):
        next(s for s in self.d.swatches if s.theme.id == "iris").click()
        for mode, light in (("light", True), ("dark", False)):
            self.d.mode_btns[mode].click()
            self.assertEqual((C["light"], self.w.theme.id, settings.theme_name()), (light, "iris", mode))
        self.d.mode_btns[""].click()
        self.assertEqual(settings.theme_name(), "")

    def test_making_one_shows_it_live_and_cancelling_brings_the_old_back(self):
        before = C["accent"]
        editor = ThemeEditor(self.d, self.w.theme, True, self.d._try)
        editor.spots["accent"]._take("#ff8800")
        self.assertNotEqual(C["accent"], before)
        with mock.patch.object(ThemeEditor, "exec", lambda e: 0):
            self.d._change(editor)
        self.assertEqual((C["accent"], self.w.theme.id), (before, themes.DEFAULT))

    def test_make_edit_delete(self):
        def fill(editor):
            editor.name.setText("Sunset")
            editor.spots["accent"]._take("#ff8800")
            editor._save()
            return 1
        with mock.patch.object(ThemeEditor, "exec", fill):
            self.d._make()
        mine = self.w.theme
        self.assertEqual((mine.name, mine.colors["accent"], settings.get("look/colours")), ("Sunset", "#FF8800", mine.id))
        self.assertFalse(self.d.edit_btn.isHidden())

        def rename(editor):
            self.assertEqual(editor.name.text(), "Sunset")
            editor.name.setText("Dawn")
            editor._save()
            return 1
        with mock.patch.object(ThemeEditor, "exec", rename):
            self.d._edit()
        self.assertEqual((self.w.theme.name, len(own()[0])), ("Dawn", 1))

        def trash(path):
            mine.path.unlink()
            return True
        def say_yes(box):
            box.buttons()[-1 if box.buttons()[-1].text() == "Delete" else 0].click()
        with mock.patch.object(QtWidgets.QMessageBox, "exec", say_yes), \
                mock.patch.object(QtCore.QFile, "moveToTrash", trash):
            self.d._delete()
        self.assertEqual((self.w.theme.id, own()[0]), (themes.DEFAULT, []))
        self.assertTrue(self.d.edit_btn.isHidden())

    def test_a_theme_file_dropped_in_the_folder_shows_up(self):
        save("From a friend", {"accent": "#38BDF8"})
        self.come_back()
        self.assertEqual(self.d.swatches[-1].theme.name, "From a friend")

    def come_back(self) -> None:
        """From the themes folder, to Settings."""
        with mock.patch.object(self.d, "isActiveWindow", lambda: True), \
                mock.patch.object(self.d, "isVisible", lambda: True):
            self.d.changeEvent(QtCore.QEvent(QtCore.QEvent.Type.ActivationChange))

    def test_a_broken_file_is_named_when_you_come_back(self):
        themes.own_folder().mkdir(parents=True, exist_ok=True)
        (themes.own_folder() / f"{'x' * 120}.json").write_text('{"accent": "red"}')
        self.come_back()
        self.assertFalse(self.d.wrong.isHidden())
        self.assertIn("xxx…", self.d.wrong.text())
        self.assertLess(self.d.minimumSizeHint().width(), 640)

    def test_changing_the_file_of_the_theme_in_use_changes_the_app(self):
        theme = save("Mine", {"accent": "#FF6666"})
        self.w._keep_theme(theme)
        self.d.fill()
        theme.path.write_text('{"name": "Mine", "accent": "#66FF66", "dark": {"card": "#101010"}}')
        self.come_back()
        self.assertEqual(self.w.theme.colors, {"accent": "#66FF66", "dark": {"card": "#101010"}})
        self.assertEqual(C["accent"], self.w.theme.palette(C["light"])["accent"])

    def test_editing_keeps_what_was_written_by_hand(self):
        self.w._set_mode("dark")
        theme = save("Mine", {"accent": "#FF6666"})
        by_hand = {"name": "Mine", "author": "me", "accent": "#FF6666", "dark": {"accent": "#8585FF", "note": "x"},
                   "light": {"accent": "#AA0000", "background": "#FFF0F0", "text": "#111111"}}
        theme.path.write_text(json.dumps(by_hand))
        self.w._keep_theme(find(theme.id))
        shown = C["accent"]

        def edit(*steps):
            def go(editor):
                self.assertEqual(C["accent"], shown)                 # opening it changes nothing
                for step in steps:
                    step(editor)
                editor._save()
                return 1
            with mock.patch.object(ThemeEditor, "exec", go):
                self.d._edit()
            return json.loads(theme.path.read_text("utf-8"))

        def give_up(editor):
            def choose(dialog):
                dialog.setCurrentColor(QtGui.QColor("#00FF00"))
                return 0
            with mock.patch.object(QtWidgets.QColorDialog, "exec", choose):
                editor.spots["accent"].click()
            self.assertEqual((editor.spots["accent"].color, C["accent"]), ("#8585FF", shown))

        self.assertEqual(edit(lambda e: e.name.setText("Yours"), give_up), by_hand | {"name": "Yours"})
        after = edit(lambda e: e.spots["accent"]._take("#00ff00"))
        self.assertEqual(after, by_hand | {"name": "Yours", "accent": "#00FF00", "dark": {"note": "x"},
                                           "light": {"background": "#FFF0F0", "text": "#111111"}})

    def test_the_spots_show_what_the_theme_wears(self):
        theme = save("Short", {"accent": "#FF0000"})
        self.w._keep_theme(theme)
        editor = ThemeEditor(self.d, theme, False, self.d._try)
        self.addCleanup(editor.deleteLater)
        editor.spots["accent"]._take("#00ff00")
        self.assertEqual((editor.spots["accent2"].color, editor._all()), ("#00FF00", {"accent": "#00FF00"}))

    def test_enter_presses_the_button_that_has_the_focus(self):
        editor = ThemeEditor(self.d, self.w.theme, True, self.d._try)
        self.addCleanup(editor.deleteLater)
        cancel = next(b for b in editor.findChildren(QtWidgets.QPushButton) if b.text() == "Cancel")
        for d in (editor, self.d):
            d.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
            d.show()
        for d, b in ((editor, cancel), (self.d, self.d.mode_btns["light"])):
            b.setFocus()
            QtTest.QTest.keyClick(b, QtCore.Qt.Key.Key_Return)
        self.assertEqual((editor.result(), own()[0], settings.theme_name()), (0, [], "light"))
        self.assertTrue(self.d.isVisible())

    def test_the_computer_going_light_changes_open_windows_too(self):
        self.w._set_mode("")
        editor = ThemeEditor(self.d, self.w.theme, True, self.d._try)
        self.addCleanup(editor.deleteLater)
        editor.spots["accent"]._take("#ff6666")
        with mock.patch.object(self.w, "_is_light", lambda: True):
            QtGui.QGuiApplication.styleHints().colorSchemeChanged.emit(QtCore.Qt.ColorScheme.Light)
            tried = themes.Theme("x", "", editor._all()).palette(True)
            self.assertEqual((C["light"], C["accent"]), (True, tried["accent"]))
            for d in (self.d, editor):
                self.assertIn(tried["accent"], d.styleSheet())
            self.assertEqual(self.d.swatches[0].colors, themes.included()[0].palette(True))

    def test_closed_dialogs_are_let_go(self):
        def dialogs():
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
            return len(self.w.findChildren(QtWidgets.QDialog))
        before = dialogs()
        with mock.patch.object(QtWidgets.QDialog, "exec", lambda d: 0):
            for _ in range(3):
                self.w._settings()
                self.w._about()
                self.w._choose_song()
                self.d._make()
        self.assertEqual(dialogs(), before)

    def test_the_keyboard_keeps_its_place_and_the_theme_in_use_is_in_sight(self):
        for i in range(24):
            last = save(f"T{i:02d}", {"accent": "#38BDF8"})
        self.w._keep_theme(last)
        self.d.setAttribute(QtCore.Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.d.fill()
        self.d.show()
        pump(seconds=0.1)
        chosen = next(s for s in self.d.swatches if s.isChecked())
        self.assertTrue(self.d._scroll.viewport().rect().intersects(
            QtCore.QRect(chosen.mapTo(self.d._scroll.viewport(), QtCore.QPoint(0, 0)), chosen.size())))
        self.d.activateWindow()
        self.d.swatches[3].setFocus()
        QtTest.QTest.keyClick(self.d.swatches[3], QtCore.Qt.Key.Key_Space)
        pump(seconds=0.1)
        self.assertEqual(self.w.theme.id, self.d.swatches[3].theme.id)
        self.assertIs(self.d.focusWidget(), self.d.swatches[3])
        QtTest.QTest.keyClick(self.d.swatches[3], QtCore.Qt.Key.Key_Tab)
        self.assertIs(self.d.focusWidget(), self.d.swatches[4])
        self.d.swatches[-1].setFocus()
        QtTest.QTest.keyClick(self.d.swatches[-1], QtCore.Qt.Key.Key_Tab)
        self.assertIs(self.d.focusWidget(), self.d.make_btn)


class LightWorkTest(unittest.TestCase):
    """While a song plays, the processor is for the song."""

    def test_the_moving_needle_redraws_a_strip_and_only_when_it_moves(self):
        with Sandbox() as box:
            w = box.window(song(box.dir / "a.wav", 60))
            self.assertTrue(pump(lambda: w._audio is not None and w.ring.width() > 200))
            w.player.pause()
            pump(seconds=0.4)
            w._ticker.stop()
            areas = []

            class Watch(QtCore.QObject):
                def eventFilter(self, _w, e):  # noqa: N802
                    if e.type() == QtCore.QEvent.Type.Paint:
                        areas.append(max(e.rect().width(), e.rect().height()))
                    return False
            watch = Watch()
            w.ring.installEventFilter(watch)
            half = (w.ring.steps() // 2) / w.ring.steps()            # on a pixel, not between two
            w.ring.set_fraction(half)
            self.assertTrue(pump(lambda: bool(areas), 1))
            areas.clear()
            w.ring.set_fraction(half + 0.1 / w.ring.steps())
            pump(seconds=0.05)
            self.assertEqual(areas, [])
            w.ring.set_fraction(half + 2 / w.ring.steps())
            self.assertTrue(pump(lambda: bool(areas), 1))
            self.assertLess(max(areas), 64)

    def test_looks_less_often_when_nothing_shows(self):
        with Sandbox() as box:
            w = box.window(song(box.dir / "a.wav", 240))
            self.assertTrue(pump(lambda: w._audio is not None))
            self.assertGreaterEqual(w._next_look(True), 60)
            self.assertEqual(w._next_look(False), 250)
            with mock.patch.object(type(w.player), "position_seconds", 239.5):
                self.assertEqual(w._next_look(True), 33)              # the next song is close


if __name__ == "__main__":
    unittest.main()
