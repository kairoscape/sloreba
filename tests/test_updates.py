"""New versions: looking for them, the card and the page, and fetching the installer.
GitHub is a small server in here."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tarfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtNetwork, QtWidgets

from src import settings, update_screen, updates
from src.settings_window import SettingsDialog
from src.widgets import load_font

from .fakes import Sandbox, app, pump

START, HOW = updates._start, updates._how    # the real ones: the tests below replace them
SETUP = b"MZ pretend installer " * 20000
NOTES = """Sloreba now sings.\r
\r
- **It sings.** Press `S` and it [sings](https://example.org/x).\r
- **Slower without *Keep pitch*** takes less <b>time</b>.
- **Two lines.** The first
  and the second.

**On 0.11?** Update from inside the app.

### Download
- **Windows:** the installer
"""


class GitHub(ThreadingHTTPServer):
    """What the next version is, and every request it got."""

    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Answer)
        self.version, self.setup, self.digest = "99.1.0", SETUP, hashlib.sha256(SETUP).hexdigest()
        self.notes = NOTES
        self.answer: bytes | None = None
        self.asked: list = []
        self.hold = threading.Event()
        self.hold.set()
        threading.Thread(target=self.serve_forever, daemon=True).start()

    @property
    def address(self) -> str:
        return f"http://127.0.0.1:{self.server_port}"


class Answer(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        hub = self.server
        hub.asked.append((self.path, dict(self.headers)))
        if self.path == "/latest":
            name = f"Sloreba-Setup-{hub.version}.exe"
            body = hub.answer if hub.answer is not None else json.dumps({
                "tag_name": f"v{hub.version}", "body": hub.notes, "assets": [
                {"name": "SHA256SUMS.txt", "size": 3, "digest": "sha256:" + "0" * 64},
                {"name": name, "size": len(SETUP), "digest": f"sha256:{hub.digest}"}]}).encode()
        elif self.path == f"/file/{hub.version}":
            body = hub.setup
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body[:1000])
            hub.hold.wait(10)
            self.wfile.write(body[1000:])
        except OSError:
            pass                                             # cancelled

    def log_message(self, *args) -> None:
        pass


class UpdatesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.box = Sandbox().__enter__()
        self.addCleanup(self.box.__exit__, None, None, None)
        self.hub = GitHub()
        self.addCleanup(self.hub.server_close)
        self.addCleanup(self.hub.shutdown)
        self.addCleanup(self.hub.hold.set)
        self.started: list[Path] = []
        self.pages: list[bool] = []
        self.folder = self.box.dir / "update"
        self.how, self.installer = "setup", mock.Mock(**{"poll.return_value": None})
        for name, value in {
            "LATEST": self.hub.address + "/latest", "FILE": self.hub.address + "/file/{0}", "SOON": 0,
            "_folder": lambda: self.folder, "_how": lambda: self.how, "_start": self._start,
            "open_page": lambda: self.pages.append(True),
        }.items():
            for module in (updates, update_screen):
                if hasattr(module, name):
                    p = mock.patch.object(module, name, value)
                    p.start()
                    self.addCleanup(p.stop)

    def _start(self, path: Path):
        self.started.append((path, path.read_bytes()))
        return self.installer

    def window(self, answer: str = "on"):
        if answer:
            settings.put("updates/check", answer)
        return self.box.window()

    def found(self):
        w = self.window()
        self.assertTrue(pump(lambda: w.updates.state == "found"), w.updates.state)
        return w

    # --- asking ------------------------------------------------------------------------------
    def test_versions(self):
        for version, than, expected in (
            ("0.10.3", "0.10.2", True), ("0.10.10", "0.10.9", True), ("1.0.0", "0.99.99", True),
            ("v0.11.0", "0.10.2", True),
            ("0.10.2", "0.10.2", False), ("0.9.9", "0.10.2", False), ("", "0.10.2", False),
            ("1.0.0-beta", "0.10.2", False), ("<b>9.9.9</b>", "0.10.2", False), ("9.9.9\n", "0.10.2", False),
        ):
            with self.subTest(version):
                self.assertEqual(updates.newer(version, than), expected)

    def test_it_looks_by_itself_until_you_turn_that_off(self):
        w = self.window(answer="")
        self.assertTrue(pump(lambda: w.updates.state == "found"))
        self.dialog(w).tell.click()
        self.assertEqual((settings.get("updates/check"), w.updates.state), ("off", ""))
        w.shut_down()
        settings.put("updates/last", "")
        self.hub.asked.clear()
        again = self.box.window()
        pump(seconds=0.3)
        self.assertEqual((self.hub.asked, again.updates.state), ([], ""))

    def test_looking_says_nothing_about_you(self):
        w = self.window(answer="")
        self.assertTrue(pump(lambda: w.updates.state == "found"))
        self.assertIn("99.1.0", w.update_card.title._full)
        (path, headers), = self.hub.asked
        self.assertEqual(path, "/latest")
        self.assertEqual({k.lower() for k in headers} - {"host", "connection", "accept-encoding"},
                         {"user-agent", "accept-language"})
        self.assertEqual((headers["User-Agent"], headers["Accept-Language"]), ("Sloreba", "en"))

    def test_once_a_day(self):
        settings.put("updates/last", str(int(time.time()) - 3600))
        self.window()
        pump(seconds=0.3)
        self.assertEqual(self.hub.asked, [])
        for last in (time.time() - 25 * 3600, time.time() + 99999, "rubbish"):       # late, a wrong clock, broken
            settings.put("updates/last", str(last))
            self.window()
            self.assertTrue(pump(lambda: self.hub.asked), last)
            self.assertTrue(pump(lambda: settings.get("updates/last") != str(last)), last)       # its answer is in
            self.hub.asked.clear()

    def test_still_there_after_a_restart_until_skipped(self):
        w = self.found()
        self.assertTrue(self.window().update_card.isVisible())
        w.update_card.no.click()                             # not now: back at the next start
        self.assertFalse(w.update_card.isVisible())
        w = self.window()
        self.assertTrue(w.update_card.isVisible())
        w.updates.skip()
        self.assertFalse(w.update_card.isVisible())
        self.assertFalse(self.window().update_card.isVisible())
        self.hub.version = "99.2.0"
        settings.put("updates/last", "")
        later = self.window()
        self.assertTrue(pump(lambda: later.updates.state == "found"))        # the one after that shows again
        self.assertIn("99.2.0", later.update_card.title._full)

    def test_nothing_new_or_no_sense_or_no_answer_stays_quiet(self):
        good = {"tag_name": "v99.1.0", "assets": []}
        for answer in (None, b"", b"<html>", b"[]", b"{}",
                       b'{"tag_name": 5}', json.dumps(good | {"tag_name": "nine"}).encode()):
            with self.subTest(answer):
                settings.put("updates/last", "")
                self.hub.asked.clear()
                self.hub.version, self.hub.answer = updates.VERSION, answer
                w = self.window()
                self.assertTrue(pump(lambda: self.hub.asked))
                pump(seconds=0.1)
                self.assertFalse(w.update_card.isVisible())

    def test_a_slow_search_for_a_proxy_does_not_hold_up_the_window(self):
        here, wait = threading.current_thread(), threading.Event()
        self.addCleanup(wait.set)
        threads = []

        def slow(_query):
            threads.append(threading.current_thread())
            wait.wait(10)
            return [QtNetwork.QNetworkProxy(QtNetwork.QNetworkProxy.ProxyType.NoProxy)]
        with mock.patch.object(QtNetwork.QNetworkProxyFactory, "systemProxyForQuery", slow):
            w = self.window()
            self.assertTrue(pump(lambda: threads))
            self.assertIsNot(threads[0], here)
            w.updates.update()
            w.updates.cancel()                               # cancelled while it still searches
            asked = len(self.hub.asked)
            wait.set()
            pump(seconds=0.3)
            self.assertEqual((len(self.hub.asked), asked), (0, 0))

    # --- installing --------------------------------------------------------------------------
    def test_update_fetches_checks_and_starts_the_installer(self):
        w = self.found()
        w.update_card.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        pump(seconds=0.2)
        self.assertEqual(self.started, [])                   # the music stops only after a click
        w.update_card.yes.click()
        (path, content), = self.started
        self.assertEqual((path.name, content), ("Sloreba-Setup-99.1.0.exe", SETUP))
        self.assertEqual(w.updates.state, "installing")
        w.shut_down()
        self.assertTrue(path.exists())                       # the installer runs from there

    def test_the_installer_is_told_to_open_the_app_again(self):
        if sys.platform != "win32":
            self.skipTest("Windows only")
        with mock.patch("subprocess.Popen") as popen:
            START(self.box.dir / "Setup.exe")
        (command,), how = popen.call_args
        self.assertEqual(command, [str(self.box.dir / "Setup.exe"), "/SILENT", "/NORESTART", "/REOPEN=1"])
        self.assertEqual(how["env"]["PYINSTALLER_RESET_ENVIRONMENT"], "1")

    def test_an_installer_that_gives_up_is_said(self):
        w = self.found()
        w.update_card.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        w.update_card.yes.click()
        pump(seconds=1.3)
        self.assertEqual(w.updates.state, "installing")      # it is still at work
        self.installer.poll.return_value = 1
        self.assertTrue(pump(lambda: w.updates.state == "failed", 3))

    # --- Linux ---------------------------------------------------------------------------------
    def test_every_kind_of_copy_gets_its_own_file(self):
        for self.how, name in (("setup", "Sloreba-Setup-9.1.0.exe"), ("folder", "Sloreba-9.1.0-linux-x86_64.tar.gz"),
                               ("appimage", "Sloreba-9.1.0-x86_64.AppImage"), ("", "")):
            assets = [{"name": n.format("9.1.0"), "size": i, "digest": "sha256:" + str(i) * 64}
                      for i, n in enumerate(updates.FILES.values(), 1)]
            release = updates._read(json.dumps({"tag_name": "v9.1.0", "assets": assets}).encode())
            size = {a["name"]: a["size"] for a in assets}.get(name, 0)
            self.assertEqual((updates._file_name("9.1.0"), release["size"]), (name, size))
            self.assertEqual(release["sha256"], str(size) * 64 if size else "")

    @unittest.skipIf(sys.platform == "win32", "Linux only")
    def test_which_copies_on_linux_update_themselves(self):
        home, mount = self.box.dir / "home", self.box.dir / "mount"
        app_file, command = home / ".local/share/sloreba/app/sloreba", home / ".local/bin/sloreba"
        inside, image = mount / "usr/lib/sloreba/sloreba", self.box.dir / "Sloreba.AppImage"
        for path in (app_file, command, inside, image):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("")
        ours = {"APPIMAGE": str(image), "APPDIR": str(mount)}
        for file, env, how in ((app_file, {}, "folder"), (inside, ours, "appimage"), (inside, {}, ""),
                               (app_file, ours, "folder")):  # started from another AppImage
            env = {"HOME": str(home), "XDG_DATA_HOME": ""} | env
            with mock.patch.object(sys, "_MEIPASS", "x", create=True), mock.patch.object(sys, "executable", str(file)), \
                    mock.patch.dict(os.environ, env):
                self.assertEqual(HOW(), how, (file, env))
        self.assertEqual(HOW(), "")                          # from source

    def linux(self, how: str, download: Path, opens: Path, open_still: bool) -> int:
        """Run the real script. open_still: the old copy didn't close."""
        gone = subprocess.Popen(["true"])
        gone.wait()
        return subprocess.run(["sh", "-c", updates.INSTALL[how], "sh", str(download),
                               str(os.getpid() if open_still else gone.pid), str(opens), str(self.box.dir / "un packed")],
                              stderr=subprocess.DEVNULL, timeout=20).returncode

    @staticmethod
    def script(path: Path, text: str) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + text)
        path.chmod(0o755)
        return path

    @unittest.skipIf(sys.platform == "win32", "Linux only")
    def test_the_folder_is_unpacked_installed_and_opened_again(self):
        d = self.box.dir / "my songs"
        opens = self.script(d / "sloreba", f'echo opened >> "{d}/log"\n')
        for code, open_still, said in ((0, False, "installed\nopened\n"), (1, True, "installed\n"),
                                       (1, False, "installed\nopened\n")):       # failed after closing: the old one
            (d / "log").unlink(missing_ok=True)
            self.script(d / "new/Sloreba-99.1.0/install.sh", f'echo installed >> "{d}/log"\nexit {code}\n')
            with tarfile.open(d / "new.tar.gz", "w:gz") as tar:
                tar.add(d / "new/Sloreba-99.1.0", "Sloreba-99.1.0")
            self.assertEqual(self.linux("folder", d / "new.tar.gz", opens, open_still), int(open_still))
            self.assertEqual((d / "log").read_text(), said)
            self.assertFalse((self.box.dir / "un packed").exists())
        (d / "new.tar.gz").write_bytes(b"no archive")
        (d / "log").unlink()
        self.assertEqual(self.linux("folder", d / "new.tar.gz", opens, True), 1)
        self.assertFalse((d / "log").exists())

    @unittest.skipIf(sys.platform == "win32", "Linux only")
    def test_the_appimage_is_replaced_where_it_is(self):
        d = self.box.dir / "my apps"
        new = self.script(d / "new", f'echo new "$@" >> "{d}/log"\n')
        new.chmod(0o644)                                     # as downloaded
        for code, log in ((0, "old --quit\nnew\n"), (3, "old --quit\n")):
            (d / "log").unlink(missing_ok=True)
            old = self.script(d / "Sloreba.AppImage", f'echo old "$@" >> "{d}/log"\nexit {code}\n')
            self.assertEqual(self.linux("appimage", new, old, code != 0), 1 if code else 0)
            self.assertEqual((d / "log").read_text(), log)
            self.assertEqual(old.read_bytes() == new.read_bytes(), code == 0)
            self.assertTrue(os.access(old, os.X_OK))
            self.assertFalse((d / "Sloreba.AppImage.new").exists())

    def test_a_wrong_file_is_never_started(self):
        cases = {"changed": SETUP[:-1] + b"!", "short": SETUP[:5000], "long": SETUP + b"more", "empty": b""}
        for name, setup in cases.items():
            with self.subTest(name):
                w = self.found()
                self.hub.setup = setup
                w.update_card.yes.click()
                self.assertTrue(pump(lambda: w.updates.state == "failed"), w.updates.state)
                self.assertEqual(self.started, [])
                self.assertFalse(self.folder.exists())
                w.update_card.yes.click()
                self.assertTrue(self.pages.pop())
                w.update_card.no.click()
                self.assertFalse(w.update_card.isVisible())

    def test_a_full_disk_is_said_and_cleaned_up(self):
        class Full:
            def write(self, _piece):
                raise OSError("No space left on device")
            close = lambda self: self.write(b"")  # noqa: E731

        w = self.found()
        with mock.patch.object(updates, "open", lambda p, how: Full() if how == "wb" else open(p, how), create=True):
            w.updates.update()
            self.assertTrue(pump(lambda: w.updates.state == "failed"), w.updates.state)
        self.assertEqual(self.started, [])
        self.assertFalse(self.folder.exists())

    def test_no_checksum_no_install(self):
        w = self.found()
        self.hub.digest = ""
        w.updates.update()
        self.assertTrue(pump(lambda: w.updates.state == "failed"))
        self.assertEqual([p for p, _h in self.hub.asked if p != "/latest"], [])

    def test_cancel_and_closing_half_way_leave_nothing(self):
        for leave in ("cancel", "close"):
            with self.subTest(leave):
                w = self.found()
                self.hub.hold.clear()                        # the installer stops half way
                w.updates.update()
                self.assertTrue(pump(lambda: w.updates.got > 0))
                w.update_card.no.click() if leave == "cancel" else w.shut_down()
                self.hub.hold.set()
                pump(seconds=0.2)
                self.assertEqual(self.started, [])
                self.assertFalse(self.folder.exists())

    def test_later_fetches_nothing_twice(self):
        w = self.found()
        w.update_card.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        w.update_card.no.click()
        self.assertFalse(w.update_card.isVisible())
        w.shut_down()
        again = self.found()                                 # the next day
        pump(seconds=0.1)
        self.hub.asked.clear()
        again.update_card.yes.click()
        self.assertTrue(pump(lambda: again.updates.state == "ready"))
        self.assertEqual([p for p, _h in self.hub.asked], ["/latest"])
        again.update_card.yes.click()
        self.assertEqual(self.started[0][1], SETUP)

    def test_a_kept_file_that_was_damaged_is_fetched_again(self):
        self.folder.mkdir()
        (self.folder / "Sloreba-Setup-99.1.0.exe").write_bytes(b"half")
        w = self.found()
        w.updates.update()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        self.assertEqual((self.folder / "Sloreba-Setup-99.1.0.exe").read_bytes(), SETUP)

    def test_old_installers_are_cleared_away(self):
        self.folder.mkdir()
        for version in (updates.VERSION, "0.1.0", "99.1.0"):
            (self.folder / f"Sloreba-Setup-{version}.exe").write_bytes(b"x")
        self.window(answer="off")
        self.assertTrue(pump(lambda: len(list(self.folder.iterdir())) == 1))
        self.assertEqual([p.name for p in self.folder.iterdir()], ["Sloreba-Setup-99.1.0.exe"])

    def test_asking_again_half_way_changes_nothing(self):
        w = self.found()
        w.updates._busy = lambda: True
        w.updates.update()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        w.updates.install()
        self.assertEqual(w.updates.state, "waiting")
        self.hub.asked.clear()
        answers = []
        w.updates.looked.connect(answers.append)
        w.updates.check_now()
        self.assertEqual(answers, ["busy"])
        w.updates.update()
        pump(seconds=0.2)
        self.assertEqual((w.updates.state, self.hub.asked), ("waiting", []))
        w.update_card.no.click()
        self.assertEqual(w.updates.state, "ready")

    def test_the_line_never_is_a_window_of_its_own(self):
        shown = []

        class Watch(QtCore.QObject):
            def eventFilter(self, thing, event):  # noqa: N802
                if (event.type() == QtCore.QEvent.Type.Show and isinstance(thing, QtWidgets.QWidget)
                        and thing.isWindow()):
                    shown.append(type(thing).__name__)
                return False
        watch = Watch()
        app().installEventFilter(watch)
        self.addCleanup(app().removeEventFilter, watch)
        self.found()
        self.assertEqual(shown, ["MainWindow"])

    def test_a_closed_window_never_looks(self):
        with mock.patch.object(updates, "SOON", 100):
            self.window().shut_down()
            pump(seconds=0.3)
        self.assertEqual(self.hub.asked, [])

    def test_waits_until_a_song_is_saved(self):
        w = self.found()
        saving = [True]
        w.updates._busy = lambda: saving[0]
        w.update_card.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        w.update_card.yes.click()
        self.assertEqual(w.updates.state, "waiting")
        pump(seconds=1.2)
        self.assertEqual(self.started, [])
        saving[0] = False
        self.assertTrue(pump(lambda: self.started))

    def test_elsewhere_it_opens_the_download_page(self):
        self.how = ""
        w = self.found()
        self.assertEqual(w.update_card.yes.text(), "Download")
        w.update_card.yes.click()
        self.assertEqual((self.pages, w.updates.state), ([True], "found"))

    # --- what is new -------------------------------------------------------------------------
    def page(self, w) -> update_screen.UpdateDialog:
        self.assertTrue(pump(lambda: w.findChildren(update_screen.UpdateDialog)))
        return w.findChildren(update_screen.UpdateDialog)[-1]

    def test_the_notes_are_read(self):
        intro, points = update_screen.notes(NOTES)
        self.assertEqual(intro, "Sloreba now sings.")
        self.assertEqual(points, [("It sings", "Press S and it sings."),
                                  ("", "Slower without Keep pitch takes less <b>time</b>."),
                                  ("Two lines", "The first and the second.")])
        self.assertEqual(update_screen.notes(""), ("", []))
        many = update_screen.notes("- **A.** " + "x" * 9999 + "\n- b" * 500)[1]
        self.assertEqual((len(many), len(many[0][1])), (update_screen.MOST_NOTES, update_screen.LONGEST))

    def test_this_version_has_notes(self):
        """Its part of CHANGELOG.md, which the app shows as What's new."""
        self.assertTrue(update_screen.notes(update_screen.notes_here())[1])

    def test_the_card_and_the_page_say_what_is_new(self):
        w = self.found()
        self.assertEqual(w.update_card.more._full, "It sings · Two lines")
        w.update_card.news.click()
        page = self.page(w)
        labels = [x for x in page.findChildren(QtWidgets.QLabel) if x.text()]
        self.assertIn("Slower without Keep pitch takes less <b>time</b>.", [x.text() for x in labels])
        self.assertEqual({x.textFormat() for x in labels}, {QtCore.Qt.TextFormat.PlainText})    # never HTML
        page.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))
        self.assertEqual((page.yes.text(), page.bar.isHidden()), ("Restart Sloreba", True))
        page.yes.click()
        self.assertTrue(pump(lambda: self.started))

    def test_small_windows_have_one_size_and_only_a_close_button(self):
        self.hub.notes = "- **It sings.** " + "And it sings a very long song. " * 12
        load_font()                                          # as in the app. Without it Windows has very wide letters here
        w = self.found()
        w.update_card.news.click()
        page = self.page(w)
        pump(seconds=0.1)
        for size in (13, 22):                                # letters are wider on some computers
            for text in page.findChildren(QtWidgets.QLabel):
                text.setStyleSheet(f"font-size: {size}px")
            for state in ("found", "getting", "ready", "waiting", "installing", "failed"):
                w.updates._set(state)
                pump(seconds=0.05)
                self.assertEqual((page.minimumSize(), page.width()), (page.maximumSize(), update_screen.WIDTH),
                                 (size, state))
        w.updates._set("found")
        if sys.platform != "win32":                          # Windows gives a dialog only that by itself
            self.assertTrue(page.windowFlags() & QtCore.Qt.WindowType.FramelessWindowHint)
            strip = page.layout().menuBar()
            self.assertEqual((strip.title.text(), strip.width()), ("New version", page.width()))
            strip.close_btn.click()
            self.assertFalse(page.isVisible())

    def test_skipping_on_the_page(self):
        w = self.found()
        w.update_card.news.click()
        self.page(w).skip.click()
        self.assertEqual((w.updates.state, settings.get("updates/skipped")), ("", "99.1.0"))

    def test_the_first_start_of_a_new_version_says_so_once(self):
        self.hub.version = updates.VERSION
        for before, found, expected in (("", "", ""), (updates.VERSION, "", ""), ("0.0.1", "", "updated"),
                                        ("", updates.VERSION, "updated"), ("99.9.9", "", "")):
            with self.subTest(before=before, found=found):
                settings.put("updates/ran", before)
                settings.put("updates/found", found)
                w = self.window()
                self.assertEqual(w.updates.state, expected)
                pump(seconds=0.2)                            # GitHub has nothing newer: the card stays
                self.assertEqual(w.updates.state, expected)
                self.assertEqual(self.window().updates.state, "")

    # --- settings ----------------------------------------------------------------------------
    def dialog(self, w) -> SettingsDialog:
        return SettingsDialog(w, lambda: w.theme, w._apply_theme, w._keep_theme, w._set_mode, w._about, None, w.updates)

    def test_the_switch(self):
        w = self.window(answer="off")
        d = self.dialog(w)
        self.assertFalse(d.tell.isChecked())
        d.tell.click()
        self.assertEqual(settings.get("updates/check"), "on")
        self.assertTrue(pump(lambda: w.updates.state == "found"))
        d.tell.click()
        self.assertEqual((settings.get("updates/check"), w.updates.state), ("off", ""))
        settings.put("updates/last", "")
        self.hub.hold.clear()
        d.tell.click()
        asked = len(self.hub.asked)
        self.assertTrue(pump(lambda: len(self.hub.asked) > asked))
        d.tell.click()                                       # off again before GitHub answered
        self.hub.hold.set()
        pump(seconds=0.3)
        self.assertEqual(w.updates.state, "")

    def test_check_now(self):
        w = self.window(answer="off")
        d = self.dialog(w)
        self.hub.version = updates.VERSION
        d.check_btn.click()
        self.assertFalse(d.check_btn.isEnabled())
        self.assertTrue(pump(d.check_btn.isEnabled))
        self.assertEqual(d.check_btn.text(), "Check again")
        self.assertIn(f"{updates.VERSION} is the newest", d.version.text())
        self.hub.answer = b"oops"
        d.check_btn.click()
        self.assertTrue(pump(d.check_btn.isEnabled))
        self.assertIn("Try again", d.check_btn.text())
        self.hub.answer, self.hub.version = None, "99.1.0"
        d.check_btn.click()
        self.assertTrue(pump(d.check_btn.isEnabled))
        self.assertEqual((d.version.text(), d.check_btn.text()), ("Sloreba 99.1.0 is here", "See what's new"))
        d.check_btn.click()
        self.assertEqual(d.result(), QtWidgets.QDialog.DialogCode.Accepted)
        page = self.page(w)
        self.assertEqual((page.yes.text(), page.skip.isHidden()), ("Update now", False))
        page.yes.click()
        self.assertTrue(pump(lambda: w.updates.state == "ready"))

    def test_check_now_goes_on_when_the_switch_is_turned_off(self):
        w = self.window(answer="on")
        self.assertTrue(pump(lambda: w.updates.state == "found"))
        w.updates.skip()
        w.updates.version = ""                               # as if it hadn't looked yet
        d = self.dialog(w)
        self.hub.hold.clear()
        d.check_btn.click()
        d.tell.click()
        self.hub.hold.set()
        self.assertTrue(pump(d.check_btn.isEnabled))
        self.assertEqual(d.check_btn.text(), "See what's new")

    def test_no_answer_does_not_bring_a_skipped_version_back(self):
        w = self.found()
        w.updates.skip()
        w.updates.version = ""
        self.hub.answer = b"oops"
        d = self.dialog(w)
        d.check_btn.click()
        self.assertTrue(pump(d.check_btn.isEnabled))
        self.assertEqual(settings.get("updates/skipped"), "99.1.0")


if __name__ == "__main__":
    unittest.main()
