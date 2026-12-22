"""Gather the licences of everything the packaged app contains into build/licenses/.

Reads the installed packages, so run it with the same Python that builds the app. It stops if a
package has no licence text: a release must not leave without it.
"""

from __future__ import annotations

import importlib.metadata as md
import platform
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.build_rubberband import COMMIT, VERSION as RUBBERBAND  # noqa: E402

OUT = ROOT / "build" / "licenses"
# package -> (licence, where the exact source is)
PACKAGES = {
    "PySide6-Essentials": ("LGPL-3.0-only (includes Qt)", "https://download.qt.io/official_releases/QtForPython/pyside6/"),
    "shiboken6": ("LGPL-3.0-only", "https://download.qt.io/official_releases/QtForPython/pyside6/"),
    "pedalboard": ("GPL-3.0 (includes JUCE, Rubber Band, FFTW, LAME, FLAC and others, see its NOTICE)",
                   "https://github.com/spotify/pedalboard/tree/v{v}"),
    "numpy": ("BSD-3-Clause and others", "https://github.com/numpy/numpy/tree/v{v}"),
    "scipy": ("BSD-3-Clause (includes OpenBLAS and the GCC runtime libraries)", "https://github.com/scipy/scipy/tree/v{v}"),
    "sounddevice": ("MIT", "https://github.com/spatialaudio/python-sounddevice/tree/{v}"),
    "cffi": ("MIT-0", "https://github.com/python-cffi/cffi/tree/v{v}"),
    "mutagen": ("GPL-2.0-or-later", "https://github.com/quodlibet/mutagen/tree/release-{v}"),
    "av": ("BSD-3-Clause (includes ffmpeg and its codec libraries, GPL and LGPL)",
           "https://github.com/PyAV-Org/PyAV/tree/v{v} and https://github.com/PyAV-Org/pyav-ffmpeg"),
}
PORTAUDIO = """PortAudio Portable Real-Time Audio Library
Copyright (c) 1999-2011 Ross Bencina and Phil Burk

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
associated documentation files (the "Software"), to deal in the Software without restriction,
including without limitation the rights to use, copy, modify, merge, publish, distribute,
sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or
substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT
NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND
NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM,
DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT
OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def main() -> int:
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(ROOT / "licenses", OUT)
    shutil.copy2(ROOT / "LICENSE", OUT / "GPL-3.0.txt")
    rows = []
    for name, (licence, source) in PACKAGES.items():
        dist = md.distribution(name)
        texts = [f for f in dist.files or [] if ".dist-info" in f.parts[0]
                 and any(w in f.name.lower() for w in ("licen", "copying", "notice", "authors"))
                 and "commercial" not in f.name.lower()]
        if not texts and "LGPL" not in licence:
            raise SystemExit(f"No licence text found for {name}.")
        for f in texts:
            target = OUT / name / "-".join(p for p in f.parts[1:] if p != "licenses")
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(dist.locate_file(f), target)
        rows.append((f"{name} {dist.version}", licence, source.format(v=dist.version)))
    copying = ROOT / "lib" / "RUBBERBAND-COPYING.txt"
    if not copying.exists():
        raise SystemExit("Run tools/build_rubberband.py first.")
    (OUT / "PortAudio.txt").write_text(PORTAUDIO, encoding="utf-8")
    (OUT / "Rubber Band").mkdir()
    shutil.copy2(copying, OUT / "Rubber Band" / "COPYING.txt")
    python_licence = next((p for p in (Path(sys.base_prefix) / "LICENSE.txt",
                                       *Path(sys.base_prefix).glob("lib/python3*/LICENSE.txt")) if p.exists()), None)
    if python_licence is None:
        raise SystemExit("Python's own LICENSE.txt was not found.")
    shutil.copy2(python_licence, OUT / "Python.txt")
    rows += [
        (f"Rubber Band Library {RUBBERBAND}", "GPL-2.0-or-later",
         f"https://github.com/breakfastquay/rubberband/tree/{COMMIT}"),
        (f"Python {platform.python_version()}", "PSF-2.0 (includes OpenSSL, Apache-2.0, and libffi, MIT)",
         f"https://www.python.org/downloads/release/python-{platform.python_version().replace('.', '')}/"),
        ("PortAudio", "MIT", "https://github.com/PortAudio/portaudio"),
        (f"PyInstaller {md.version('pyinstaller')} (start-up code)", "GPL-2.0-or-later with an exception for built apps",
         f"https://github.com/pyinstaller/pyinstaller/tree/v{md.version('pyinstaller')}"),
    ]
    table = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in rows)
    (OUT / "THIRD_PARTY.md").write_text(
        "# What Sloreba is built from\n\n"
        "Sloreba is free software: GPL-3.0-or-later. Copyright (C) 2026 Kairoscape Innovations.\n"
        "Its source is at https://github.com/kairoscape/sloreba, at the tag of this version.\n\n"
        "It contains these libraries, unmodified. The last column is where to get the exact source.\n"
        "Qt is used under the LGPL: its libraries are separate files here and can be replaced.\n"
        "The licence texts are in this folder.\n\n"
        f"| Part | Licence | Source |\n|---|---|---|\n{table}\n", encoding="utf-8", newline="\n")
    print(f"Licences of {len(rows)} parts in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
