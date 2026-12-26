"""Gather the licences of everything the packaged app contains into build/licenses/.

Reads the installed packages, so run it with the same Python that builds the app. It stops if a
package has no licence text: a release must not leave without it.
"""

from __future__ import annotations

import hashlib
import importlib.metadata as md
import json
import platform
import posixpath
import re
import shutil
import subprocess
import sys
import tarfile
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.build_rubberband import COMMIT, VERSION as RUBBERBAND  # noqa: E402

OUT = ROOT / "build" / "licenses"
# package -> (licence, where the exact source is)
PACKAGES = {
    "PySide6-Essentials": ("LGPL-3.0-only", "https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{v}-src/"),
    "shiboken6": ("LGPL-3.0-only", "https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-{v}-src/"),
    "pedalboard": ("GPL-3.0 (includes JUCE, Rubber Band, FFTW, LAME, FLAC and others, see its NOTICE)",
                   "https://github.com/spotify/pedalboard/tree/v{v}"),
    "numpy": ("BSD-3-Clause and others (includes OpenBLAS and the GCC runtime libraries)", "https://github.com/numpy/numpy/tree/v{v}"),
    "sounddevice": ("MIT", "https://github.com/spatialaudio/python-sounddevice/tree/{v}"),
    "cffi": ("MIT-0", "https://github.com/python-cffi/cffi/tree/v{v}"),
    "mutagen": ("GPL-2.0-or-later", "https://github.com/quodlibet/mutagen/tree/release-{v}"),
    "av": ("BSD-3-Clause (includes ffmpeg and its codec libraries, GPL and LGPL)",
           "https://github.com/PyAV-Org/PyAV/tree/v{v} and https://github.com/PyAV-Org/pyav-ffmpeg"),
}
NO_TEXT = {"PySide6-Essentials", "shiboken6"}     # their packages carry none: LGPL-3.0.txt is ours
# The parts of Qt that are inside the PySide6 package, from the same version of Qt. Qt itself
# contains code by others (FreeType, HarfBuzz, libpng...), whose notices are in its source.
QT = "6.12.1"
QT_SOURCE = f"https://download.qt.io/official_releases/qt/{QT.rsplit('.', 1)[0]}/{QT}/submodules/"
QT_PARTS = {
    "qtbase": "cd837bb9fd631e20439a04eaa0c2f252f19ad92fdf5adf10229d0fbc2fab2d53",
    "qtsvg": "6a7157a9a0556a129ae6582c7fbe57a0d6c0b83083cfcbd38d5d4a93b30c46e1",
    "qtimageformats": "20a40732228cf0734c5b2335d4a816c1cab97dcdcc6d13073c0b1065e1c6c608",
    "qtwayland": "226cafcfd3b8c009f178d157d0772f902f6ee693ee39d219aba50eef0473c143",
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


def _download(url: str, sha256: str) -> Path:
    path = ROOT / "build" / "downloads" / url.rsplit("/", 1)[1]
    path.parent.mkdir(parents=True, exist_ok=True)
    for left in (3, 2, 1, 0):
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256:
            return path
        if not left:
            break
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(path, "wb") as f:
                shutil.copyfileobj(r, f)
        except OSError as exc:
            print(f"{url}: {exc}", file=sys.stderr)
            time.sleep(5)
    raise SystemExit(f"{url} can't be downloaded, or isn't the expected file.")


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value] if value else []


def qt_notices(archive: Path) -> str:
    """The notices of the code by others inside one part of Qt: from its qt_attribution.json files,
    its REUSE.toml files, and source files whose first lines name a licence other than Qt's own."""
    entries, texts, marked = [], {}, {}
    with tarfile.open(archive) as tar:
        for m in tar:
            top = m.name.split("/")[0]
            if m.isfile() and "/src/" in m.name and m.name.endswith((".c", ".cpp", ".h", ".hpp")):
                head = tar.extractfile(m).read(3000).decode("utf-8", errors="replace")
                licence = re.search(r"SPDX-License-Identifier: *(.+)", head)
                if licence and "Qt-Commercial" not in licence[1]:
                    holders = re.findall(r"(?:SPDX-FileCopyrightText:|Copyright \(C\)) *(.+)", head)
                    marked.setdefault((licence[1].strip(" */\r"), tuple(holders)), []).append(m.name)
            if "/src/" in m.name and m.name.endswith("/REUSE.toml"):
                for note in tomllib.loads(tar.extractfile(m).read().decode()).get("annotations", []):
                    licence = " AND ".join(_as_list(note.get("SPDX-License-Identifier")))
                    if licence and "Qt-Commercial" not in licence:
                        holders = tuple(_as_list(note.get("SPDX-FileCopyrightText")))
                        marked.setdefault((licence, holders), []).extend(
                            posixpath.join(posixpath.dirname(m.name), p) for p in _as_list(note.get("path")))
            if m.name.endswith("/qt_attribution.json"):
                for e in _as_list(json.loads(tar.extractfile(m).read().decode("utf-8-sig"), strict=False)):
                    if "libs" in (e.get("QtParts") or ["libs"]):
                        here = posixpath.dirname(m.name)
                        files = [posixpath.normpath(posixpath.join(here, e.get("Path") or "", f)) for key in
                                 ("LicenseFile", "LicenseFiles", "CopyrightFile") for f in _as_list(e.get(key))]
                        # "Path" is where the code is; the licence is beside it or beside the list.
                        beside = [posixpath.normpath(posixpath.join(here, f)) for key in
                                  ("LicenseFile", "LicenseFiles", "CopyrightFile") for f in _as_list(e.get(key))]
                        entries.append((e, list(zip(files, beside, strict=True))))
    wanted = {name for _, pairs in entries for pair in pairs for name in pair}
    ids = sorted({i for licence, _ in marked for i in re.findall(r"[A-Za-z0-9.-]+", licence)
                  if i not in ("AND", "OR", "WITH")})
    wanted |= {f"{top}/LICENSES/{i}.txt" for i in ids}
    with tarfile.open(archive) as tar:
        for m in tar:
            if m.name in wanted and m.isfile():
                texts[m.name] = tar.extractfile(m).read().decode("utf-8", errors="replace")
    out = []
    for e, pairs in entries:
        part = [f"{'=' * 90}\n{e.get('Name')} {e.get('Version', '')}".rstrip(), f"Licence: {e.get('License', '')}",
                e.get("Homepage", ""), "\n".join(map(str, _as_list(e.get("Copyright"))))]
        for name, beside in pairs:
            text = texts.get(beside) or texts.get(name)
            if text is None:
                raise SystemExit(f"{archive.name}: {beside} is missing (for {e.get('Name')}).")
            part.append(text.strip())
        out.append("\n\n".join(p for p in part if p))
    if marked:
        out.append(f"{'=' * 90}\nSource files with a licence of their own")
        out += [f"{licence}\n" + "".join(f"  {h.strip()}\n" for h in holders)
                + "\n".join(f"  {n.split('/', 1)[1]}" for n in names) for (licence, holders), names in marked.items()]
        for i in ids:
            if f"{top}/LICENSES/{i}.txt" not in texts:
                raise SystemExit(f"{archive.name} has no text for the licence {i}.")
            out.append(f"---- {i} ----\n\n{texts[f'{top}/LICENSES/{i}.txt'].strip()}")
    return "\n\n".join(out) + "\n"


def system_libraries(sources) -> list[Path]:
    """Linux: a list of the system's own libraries among the packed files, with their notices."""
    out = ROOT / "build" / "system-licenses"
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    found: dict[str, list[str]] = {}
    for src in sorted({str(Path(s).resolve()) for s in sources}):
        if not src.startswith(("/usr/", "/lib")):
            continue                             # from a Python package: listed in THIRD_PARTY.md
        for path in (src, src.removeprefix("/usr")):
            said = subprocess.run(["dpkg", "-S", path], capture_output=True, text=True).stdout
            owner = next((x.split(": ")[0] for x in said.splitlines() if not x.startswith("diversion")), None)
            if owner:
                break
        else:
            raise SystemExit(f"{src} is packed but belongs to no Debian package: its licence is unknown.")
        found.setdefault(owner.split(",")[0], []).append(Path(src).name)
    rows, common = [], set()
    for package, files in sorted(found.items()):
        name = package.split(":")[0]
        source, version = subprocess.run(
            ["dpkg-query", "-W", "-f", "${source:Package} ${source:Version}", package],
            capture_output=True, text=True, check=True).stdout.split()
        notice = Path(f"/usr/share/doc/{name}/copyright").read_text(encoding="utf-8", errors="replace")
        (out / f"{name}.txt").write_text(notice, encoding="utf-8")
        common.update(re.findall(r"/usr/share/common-licenses/([A-Za-z0-9.+-]*[A-Za-z0-9])", notice))
        rows.append(f"| {', '.join(files)} | {name} | https://launchpad.net/ubuntu/+source/{source}/{version} |")
    for text in sorted(common):
        if (path := Path("/usr/share/common-licenses") / text).is_file():
            shutil.copyfile(path, out / f"licence {text}.txt")
    (out / "README.md").write_text(
        "# System libraries in this download\n\nUnmodified copies from Ubuntu. Each package's notice is in the "
        "file with its name; the licences they refer to are the files called \"licence ...\".\n\n"
        "| Files | Package | Source |\n|---|---|---|\n" + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"System libraries from {len(rows)} packages: {', '.join(sorted(found))}")
    return sorted(out.iterdir())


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
        if not texts and name not in NO_TEXT:
            raise SystemExit(f"No licence text found for {name}.")
        for f in texts:
            target = OUT / name / "-".join(p for p in f.parts[1:] if p != "licenses")
            target.parent.mkdir(exist_ok=True)
            shutil.copy2(dist.locate_file(f), target)
        rows.append((f"{name} {dist.version}", licence, source.format(v=dist.version)))
    if md.version("PySide6-Essentials") != QT:
        raise SystemExit("PySide6 has another version: update QT and QT_PARTS here.")
    (OUT / "Qt").mkdir()
    for part, sha in QT_PARTS.items():
        archive = _download(f"{QT_SOURCE}{part}-everywhere-src-{QT}.tar.xz", sha)
        (OUT / "Qt" / f"{part}.txt").write_text(qt_notices(archive), encoding="utf-8")
    rows.append((f"Qt {QT} (" + ", ".join(QT_PARTS) + ")",
                 "LGPL-3.0-only (the code by others inside it is listed in the Qt folder)", QT_SOURCE))
    copying = ROOT / "lib" / "RUBBERBAND-COPYING.txt"
    if not copying.exists():
        raise SystemExit("Run tools/build_rubberband.py first.")
    (OUT / "PortAudio.txt").write_text(PORTAUDIO, encoding="utf-8")
    (OUT / "Rubber Band").mkdir()
    shutil.copy2(copying, OUT / "Rubber Band" / "COPYING.txt")
    shutil.copy2(ROOT / "assets" / "fonts" / "OFL.txt", OUT / "Cabin.txt")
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
        ("Cabin (the typeface)", "OFL-1.1", "https://github.com/impallari/Cabin"),
        (f"PyInstaller {md.version('pyinstaller')} (start-up code)", "GPL-2.0-or-later with an exception for built apps",
         f"https://github.com/pyinstaller/pyinstaller/tree/v{md.version('pyinstaller')}"),
    ]
    more = ""
    if sys.platform == "win32":
        (OUT / "AppImage-runtime.txt").unlink()
    else:
        fftw = re.search(rb"fftw-(\d+\.\d+\.\d+)", (ROOT / "lib" / "librubberband.so").read_bytes())
        if fftw:                                             # built into it (see build_rubberband.py)
            rows.append((f"FFTW {fftw[1].decode()} (inside Rubber Band)", "GPL-2.0-or-later",
                         f"https://www.fftw.org/fftw-{fftw[1].decode()}.tar.gz"))
        rows.append(("AppImage runtime 20251108 (only in the .AppImage)", "MIT (includes libfuse, LGPL-2.1, and others)",
                     "https://github.com/AppImage/type2-runtime/tree/20251108"))
        more = "Libraries taken from the Ubuntu system are listed in the folder \"system\".\n"
    table = "\n".join(f"| {a} | {b} | {c} |" for a, b, c in rows)
    (OUT / "THIRD_PARTY.md").write_text(
        "# What Sloreba is built from\n\n"
        "Sloreba is free software: GPL-3.0-or-later. Copyright (C) 2026 Kairoscape.\n"
        "Its source is at https://github.com/kairoscape/sloreba, at the tag of this version.\n\n"
        "It contains these libraries, unmodified. The last column is where to get the exact source.\n"
        "Qt is used under the LGPL: its libraries are separate files here and can be replaced.\n"
        f"The licence texts are in this folder.\n{more}\n"
        f"| Part | Licence | Source |\n|---|---|---|\n{table}\n", encoding="utf-8", newline="\n")
    print(f"Licences of {len(rows)} parts in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
