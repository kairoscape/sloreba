"""The recipes the downloads are built from: read here, because they only run when a release is made."""

from __future__ import annotations

import ast
import unittest

from src.app import ROOT


class RecipeTest(unittest.TestCase):
    def test_every_script_can_be_read(self):
        found = [*(ROOT / "packaging").glob("*.spec"), *(ROOT / "packaging").glob("*.py"), *(ROOT / "tools").glob("*.py")]
        self.assertTrue([p for p in found if p.suffix == ".spec"])
        for path in found:
            with self.subTest(path.name):
                ast.parse(path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
