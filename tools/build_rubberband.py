"""Build the Rubber Band Library into lib/, from its official source.

    python tools/build_rubberband.py [path/to/source.tar.gz]

Downloads the pinned release from GitHub (checked against a fixed SHA-256) and compiles its
single-file build into one shared library. Needs a C++ compiler: Visual Studio Build Tools on
Windows, g++ or clang++ elsewhere. Rubber Band is GPL-2.0-or-later.
"""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

VERSION = "4.0.0"
COMMIT = "1d95888bec3ae0a17c0c4af791810d5a63f6bc35"
URL = f"https://github.com/breakfastquay/rubberband/archive/{COMMIT}.tar.gz"
# Of the unpacked files, not the archive: GitHub may compress the same files differently.
SHA256 = "b2821c0134daef826090754736e18f793ee254efb8b1e38cc86e16a402dacd0c"

LIB = Path(__file__).resolve().parent.parent / "lib"
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"


def digest(tar: tarfile.TarFile) -> str:
    h = hashlib.sha256()
    for m in sorted((m for m in tar.getmembers() if m.isfile()), key=lambda m: m.name):
        h.update(m.name.split("/", 1)[1].encode() + b"\0")
        h.update(hashlib.sha256(tar.extractfile(m).read()).digest())
    return h.hexdigest()


def compile_windows(src: Path, out: Path, work: Path) -> None:
    root = subprocess.run(
        [VSWHERE, "-latest", "-products", "*", "-requires", "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath"], capture_output=True, text=True, check=True).stdout.strip()
    if not root:
        raise SystemExit("Visual Studio Build Tools with the C++ workload are needed.")
    vcvars = Path(root) / "VC" / "Auxiliary" / "Build" / "vcvars64.bat"
    bat = work / "build.bat"
    bat.write_text(
        "@echo off\r\n"
        f'call "{vcvars}" >nul || exit /b 1\r\n'
        # /MT: no separate Visual C++ runtime needed on the user's computer
        f'cl /nologo /LD /MT /O2 /EHsc /std:c++17 /DNOMINMAX /D_USE_MATH_DEFINES /I"{src}" '
        f'"{src / "single" / "RubberBandSingle.cpp"}" /Fe:"{out}"\r\n', encoding="utf-8")
    subprocess.run(["cmd", "/c", str(bat)], cwd=work, check=True)


def compile_unix(src: Path, out: Path) -> None:
    cxx = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        raise SystemExit("A C++ compiler is needed (for example: sudo apt install g++).")
    extra = ["-framework", "Accelerate"] if sys.platform == "darwin" else ["-static-libstdc++", "-static-libgcc"]
    subprocess.run([cxx, "-O3", "-std=c++17", "-fPIC", "-shared", f"-I{src}",
                    str(src / "single" / "RubberBandSingle.cpp"), "-o", str(out), *extra], check=True)


def main() -> int:
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        print(f"Downloading Rubber Band {VERSION} source...")
        with urllib.request.urlopen(URL, timeout=120) as r:  # noqa: S310 (fixed https address)
            data = r.read()
    LIB.mkdir(exist_ok=True)
    name = {"win32": "rubberband.dll", "darwin": "librubberband.dylib"}.get(sys.platform, "librubberband.so")
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            got = digest(tar)
            if got != SHA256:
                raise SystemExit(f"The Rubber Band source is not the expected one ({got}).")
            tar.extractall(tmp, filter="data")
        src = next(p for p in Path(tmp).iterdir() if p.is_dir())
        built = Path(tmp) / name
        print("Compiling (about a minute)...")
        if sys.platform == "win32":
            compile_windows(src, built, Path(tmp))
        else:
            compile_unix(src, built)
        shutil.copy2(built, LIB / name)
        shutil.copy2(src / "COPYING", LIB / "RUBBERBAND-COPYING.txt")
    print(f"Built {LIB / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
