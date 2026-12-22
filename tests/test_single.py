"""Opening several songs at once from the file manager must give one app, not several."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
import uuid
from pathlib import Path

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


class SingleTest(unittest.TestCase):
    def test_four_at_once(self):
        root = Path(__file__).resolve().parent.parent
        slug = f"sloreba-test-{uuid.uuid4().hex[:8]}"
        copies = [subprocess.Popen([sys.executable, "-c", COPY, slug, f"song{i}"], cwd=root, text=True,
                                   env={**os.environ, "PYTHONPATH": str(root)}, stdout=subprocess.PIPE)
                  for i in range(4)]
        said = sorted(p.communicate(timeout=40)[0].strip() for p in copies)
        self.assertEqual(said, ["handed over"] * 3 + ["the app: song0 song1 song2 song3"])


if __name__ == "__main__":
    unittest.main()
