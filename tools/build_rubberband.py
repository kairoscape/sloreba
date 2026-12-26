"""Build the native parts into lib/: Rubber Band, from its official source, and Sloreba's filters.

    python tools/build_rubberband.py [path/to/source.tar.gz]
    python tools/build_rubberband.py --filters                  only the filters (native/biquads.cpp)

Downloads the pinned release from GitHub (checked against a fixed SHA-256) and compiles its
single-file build into one shared library. Needs a C++ compiler: Visual Studio Build Tools on
Windows, g++ or clang++ elsewhere. On Linux it uses FFTW if that is installed (libfftw3-dev), which is much
faster. Both are GPL-2.0-or-later.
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

# What the single-file build sets by itself, but with FFTW instead of its own Fourier transform.
WITH_FFTW = ["-DALREADY_CONFIGURED", "-DUSE_BQRESAMPLER=1", "-DNO_TIMING=1", "-DNO_THREADING=1", "-DNO_THREAD_CHECKS=1",
             "-DNDEBUG", "-DHAVE_FFTW3=1", "-DFFTW_DOUBLE_ONLY=1"]

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "lib"
VSWHERE = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe"


def digest(tar: tarfile.TarFile) -> str:
    h = hashlib.sha256()
    for m in sorted((m for m in tar.getmembers() if m.isfile()), key=lambda m: m.name):
        h.update(m.name.split("/", 1)[1].encode() + b"\0")
        h.update(hashlib.sha256(tar.extractfile(m).read()).digest())
    return h.hexdigest()


def compile_windows(code: Path, include: Path, out: Path, work: Path) -> None:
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
        f'cl /nologo /LD /MT /O2 /EHsc /std:c++17 /DNOMINMAX /D_USE_MATH_DEFINES /I"{include}" '
        f'"{code}" /Fe:"{out}"\r\n', encoding="utf-8")
    subprocess.run(["cmd", "/c", str(bat)], cwd=work, check=True)


def compile_unix(code: Path, include: Path, out: Path) -> None:
    cxx = os.environ.get("CXX") or shutil.which("g++") or shutil.which("clang++")
    if not cxx:
        raise SystemExit("A C++ compiler is needed (for example: sudo apt install g++).")
    obj = out.with_suffix(".o")
    mac = sys.platform == "darwin"
    extra = ["-framework", "Accelerate"] if mac else ["-static-libstdc++", "-static-libgcc"]
    flags, ways = ["-O3", "-std=c++17", "-fPIC", f"-I{include}"], [([], [])]
    if code.name == "RubberBandSingle.cpp" and not mac:
        # The fast way first: with FFTW inside, slowing a song takes a third to half less of the processor.
        # What comes out is the same to about -150 dB. Fast maths only here, where the code is compiled: given
        # to the linker, older compilers let it change how the whole app calculates.
        ways.insert(0, (["-ffast-math", *WITH_FFTW], ["-l:libfftw3.a", "-Wl,--exclude-libs,ALL"]))
    for last, (compile_with, link_with) in ((w is ways[-1], w) for w in ways):
        try:
            for step in ([*flags, *compile_with, "-c", str(code), "-o", str(obj)],
                         ["-shared", str(obj), "-o", str(out), *link_with, *extra]):
                subprocess.run([cxx, *step], check=True, stderr=None if last else subprocess.DEVNULL)
            return
        except subprocess.CalledProcessError:
            if last:
                raise
            print("Without FFTW: works the same, but takes more of the processor. (sudo apt install libfftw3-dev)")


def build(code: Path, include: Path, name: str) -> None:
    file = {"win32": f"{name}.dll", "darwin": f"lib{name}.dylib"}.get(sys.platform, f"lib{name}.so")
    LIB.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # the compiler may linger
        built = Path(tmp) / file
        if sys.platform == "win32":
            compile_windows(code, include, built, Path(tmp))
        else:
            compile_unix(code, include, built)
        shutil.copy2(built, LIB / file)
    print(f"Built {LIB / file}")


def main() -> int:
    build(ROOT / "native" / "biquads.cpp", ROOT / "native", "biquads")
    if "--filters" in sys.argv:
        return 0
    if len(sys.argv) > 1:
        data = Path(sys.argv[1]).read_bytes()
    else:
        print(f"Downloading Rubber Band {VERSION} source...")
        with urllib.request.urlopen(URL, timeout=120) as r:  # noqa: S310 (fixed https address)
            data = r.read()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # the compiler may linger
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            got = digest(tar)
            if got != SHA256:
                raise SystemExit(f"The Rubber Band source is not the expected one ({got}).")
            tar.extractall(tmp, filter="data")
        src = next(p for p in Path(tmp).iterdir() if p.is_dir())
        print("Compiling (about a minute)...")
        build(src / "single" / "RubberBandSingle.cpp", src, "rubberband")
        shutil.copy2(src / "COPYING", LIB / "RUBBERBAND-COPYING.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
