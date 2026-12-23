"""What happens before the window is there."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest


class StartTest(unittest.TestCase):
    def run_python(self, code: str, **extra: str) -> str:
        env = {k: v for k, v in os.environ.items() if k != "OPENBLAS_NUM_THREADS"} | extra
        done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=100)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def test_numpy_loads_with_one_thread_and_other_programs_never_notice(self):
        code = ("import builtins, os; load = builtins.__import__; seen = []\n"
                "def look(name, *a, **k):\n"
                "    if name == 'numpy' and not seen: seen.append(os.environ.get('OPENBLAS_NUM_THREADS'))\n"
                "    return load(name, *a, **k)\n"
                "builtins.__import__ = look\n"
                "import src.main\n"
                "print(seen[0], os.environ.get('OPENBLAS_NUM_THREADS'))")
        self.assertEqual(self.run_python(code), "1 None")
        self.assertEqual(self.run_python(code, OPENBLAS_NUM_THREADS="3"), "1 3")


if __name__ == "__main__":
    unittest.main()
