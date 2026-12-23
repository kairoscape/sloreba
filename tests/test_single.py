"""Opening several songs at once from the file manager must give one app, not several."""

from __future__ import annotations

import os
import subprocess
import sys
import time
import unittest
import tempfile
import uuid
from pathlib import Path
from unittest import mock

from PySide6 import QtCore, QtNetwork

from src import main, single

from .fakes import app

COPY = """
import sys
from PySide6 import QtCore
import src.single as single
single.SLUG = sys.argv[1]
app = QtCore.QCoreApplication([])
listener = single.become_the_app(sys.argv[2])
if listener is None:
    print("handed over")
else:
    got = [sys.argv[2]]
    def opened(path):
        got.append(path)
        if len(got) == 4:
            QtCore.QTimer.singleShot(200, app.quit)
    listener.opened.connect(opened)
    QtCore.QTimer.singleShot(20000, app.quit)
    app.exec()
    listener.close()
    print("the app:", *sorted(got))
"""


RUNNING = """
import sys
from PySide6 import QtCore
import src.single as single
single.SLUG = sys.argv[1]
app = QtCore.QCoreApplication([])
listener = single.become_the_app("")
listener.busy = lambda: sys.argv[2] == "busy"
listener.quit_asked.connect(app.quit)
QtCore.QTimer.singleShot(30000, app.quit)
print("ready", flush=True)
app.exec()
listener.close()
"""


class SingleTest(unittest.TestCase):
    def setUp(self):
        self.slug = f"sloreba-test-{uuid.uuid4().hex[:8]}"
        patch = mock.patch.object(single, "SLUG", self.slug)
        patch.start()
        self.addCleanup(patch.stop)
        app()

    def running(self, state):
        root = Path(__file__).resolve().parent.parent
        p = subprocess.Popen([sys.executable, "-c", RUNNING, self.slug, state], cwd=root, text=True,
                             env={**os.environ, "PYTHONPATH": str(root)}, stdout=subprocess.PIPE)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline().strip(), "ready")
        return p

    def test_quit_for_the_installers(self):
        self.assertTrue(single.ask_to_quit(5))                   # nobody there
        p = self.running("idle")
        self.assertTrue(single.ask_to_quit(20))
        p.wait(5)

    def test_quit_says_no_while_saving(self):
        p = self.running("busy")
        self.assertFalse(single.ask_to_quit(20))
        self.assertIsNone(p.poll())

    def test_a_damaged_lock_does_not_keep_the_app_shut(self):
        path = Path(single._lock().fileName())
        for body in (b"", bytes(40)):
            path.write_bytes(body)
            self.assertTrue(single.ask_to_quit(5))
            start = time.monotonic()
            listener = single.become_the_app("")
            self.assertIsNotNone(listener)
            self.assertIsNotNone(listener._lock)
            self.assertLess(time.monotonic() - start, 8)
            listener.close()

    def test_opens_without_a_place_for_the_lock(self):
        with tempfile.TemporaryDirectory() as d:
            lock = QtCore.QLockFile(os.path.join(d, "missing", "x.lock"))
            with mock.patch.object(single, "_lock", lambda: lock):
                self.assertTrue(single.ask_to_quit(5))
                listener = single.become_the_app("")
                self.assertIsNotNone(listener)
                listener.close()

    def test_programs_we_start_get_the_systems_libraries(self):
        with mock.patch.object(sys, "_MEIPASS", "/opt/s/_internal", create=True), \
                mock.patch.object(sys, "platform", "linux"), \
                mock.patch.dict(os.environ, {"LD_LIBRARY_PATH": "/opt/s/_internal:/x", "LD_LIBRARY_PATH_ORIG": "/x",
                                             "QT_PLUGIN_PATH": "/opt/s/_internal/plugins"}):
            main._own_libraries_stay_ours()
            self.assertEqual(os.environ["LD_LIBRARY_PATH"], "/x")
            self.assertNotIn("QT_PLUGIN_PATH", os.environ)

    def test_a_missing_sound_library_is_noticed(self):
        self.assertEqual(main._sound_library(), "ok")
        with mock.patch.dict(sys.modules, {"sounddevice": None}):
            self.assertNotEqual(main._sound_library(), "ok")

    def test_a_passing_oddity_starts_no_second_copy(self):
        """Windows can give another error, or no owner, for a moment while copies compete."""
        self.running("idle")
        real, answers = single._owned, iter([False] * 4)
        with mock.patch.object(single, "_owned", lambda lock: next(answers, None) is None and real(lock)), \
                mock.patch.object(single, "hand_over", side_effect=[False] * 6 + [True]):
            self.assertIsNone(single.become_the_app("song"))

    def test_an_answer_that_comes_early_is_heard(self):
        self.running("idle")
        real = QtNetwork.QLocalSocket.waitForBytesWritten

        def slow(socket, ms):                                    # the answer is there before we listen for it
            real(socket, ms)
            return socket.bytesAvailable() > 0 or socket.waitForReadyRead(5000)

        with mock.patch.object(QtNetwork.QLocalSocket, "waitForBytesWritten", slow):
            start = time.monotonic()
            self.assertTrue(single.hand_over("song"))
        self.assertLess(time.monotonic() - start, 4)

    def test_four_at_once(self):
        for _ in range(3):
            with self.subTest():
                self.four_at_once()

    def four_at_once(self):
        root = Path(__file__).resolve().parent.parent
        copies = [subprocess.Popen([sys.executable, "-c", COPY, self.slug, f"song{i}"], cwd=root, text=True,
                                   env={**os.environ, "PYTHONPATH": str(root)}, stdout=subprocess.PIPE)
                  for i in range(4)]
        said = sorted(p.communicate(timeout=40)[0].strip() for p in copies)
        self.assertEqual(said, ["handed over"] * 3 + ["the app: song0 song1 song2 song3"])


if __name__ == "__main__":
    unittest.main()
