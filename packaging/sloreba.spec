# PyInstaller recipe for Windows and Linux:  python -m PyInstaller packaging/sloreba.spec
# Result: dist/Sloreba/. Run tools/build_rubberband.py and tools/collect_licenses.py first.
import os
import re
import sys
from pathlib import Path

ROOT = Path(SPECPATH).parent
WINDOWS = sys.platform == "win32"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "src/__init__.py").read_text(encoding="utf-8"))[1]
lib = ROOT / "lib" / ("rubberband.dll" if WINDOWS else "librubberband.so")
assert lib.exists(), "run tools/build_rubberband.py first"
assert (ROOT / "build/licenses/THIRD_PARTY.md").exists(), "run tools/collect_licenses.py first"
sys.path.insert(0, str(ROOT))
from tools.collect_licenses import system_libraries  # noqa: E402

version_file = None
if WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)
    nums = tuple(int(n) for n in re.findall(r"\d+", VERSION)[:3]) + (0,)
    version_file = VSVersionInfo(ffi=FixedFileInfo(filevers=nums, prodvers=nums), kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "Kairoscape"), StringStruct("ProductName", "Sloreba"),
            StringStruct("FileDescription", "Sloreba"), StringStruct("FileVersion", VERSION),
            StringStruct("ProductVersion", VERSION), StringStruct("OriginalFilename", "Sloreba.exe"),
            StringStruct("LegalCopyright", "Copyright (C) 2026 Kairoscape. GPL-3.0-or-later.")])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])])])

binaries = [(str(lib), "lib"), (str(lib.with_name("biquads.dll" if WINDOWS else "libbiquads.so")), "lib")]
if not WINDOWS:                              # Windows gets PortAudio from the sounddevice package
    import ctypes.util
    import subprocess
    name = ctypes.util.find_library("portaudio")
    assert name, "sudo apt install libportaudio2"
    listing = subprocess.run(["ldconfig", "-p"], capture_output=True, text=True, check=True).stdout
    places = [str(Path(d) / name) for d in os.environ.get("LD_LIBRARY_PATH", "").split(":") if d]
    places += [x.split("=> ")[1] for x in listing.splitlines() if name in x and "x86-64" in x]
    binaries.append((next(p for p in places if Path(p).exists()), "."))

a = Analysis(
    [str(ROOT / "sloreba.pyw")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=[(str(ROOT / "assets"), "assets"), (str(ROOT / "build/licenses"), "licenses"), (str(ROOT / "LICENSE"), "."),
           (str(ROOT / "CHANGELOG.md"), ".")],            # shown as What's new
    hiddenimports=["av", "PySide6.QtNetwork", "PySide6.QtSvg"] + ([] if WINDOWS else ["PySide6.QtDBus"]),
    runtime_hooks=[] if WINDOWS else [str(ROOT / "packaging/linux_portaudio.py")],
    # Not unittest or pydoc: numpy imports them. On Windows, Windows itself makes the safe connections
    # (see updates.secure) and Python has its own checksums, so no copy of OpenSSL is needed for either.
    excludes=["tkinter", "test"] + (["_ssl", "_hashlib", "PySide6.QtDBus"] if WINDOWS else []),
)


def wanted(name: str) -> bool:
    n = name.replace("\\", "/").lower()
    if "portaudio-binaries" in n:           # only the one this build uses (never the ASIO ones)
        return n.endswith("libportaudio64bit.dll")
    if "libasound.so" in n:                  # must match the sound setup of the computer it runs on
        return False
    if WINDOWS and re.search(r"(libcrypto|libssl)-3|qopensslbackend|qdirect2d|qminimal|/q(icns|tga|wbmp)\.dll", n):
        return False
    if not WINDOWS and re.search(            # GTK (see linux.like_the_desktop), screens without a desktop, news of
            r"libqgtk3|/libq(eglfs|linuxfb|minimal|minimalegl|vnc|vkkhrdisplay)\.so|libqt6eglfs"
            r"|egldeviceintegrations|/networkinformation/"        # the network (it loads the desktop's own modules)
            r"|libmvec\.so", n):             # and a part of the C library, which has to be the computer's own
        return False
    return not ("opengl32sw" in n or "/translations/" in n or "qtvirtualkeyboard" in n)


def still_needed(packed: list) -> list:
    """Without the system libraries that only something we left out had asked for.
    Those we name ourselves stay: the app opens PortAudio by its name, so nothing else asks for it."""
    from PyInstaller.depend.bindepend import get_imports

    by_name = {Path(b[0]).name: b for b in packed}
    system = {n for n, b in by_name.items() if b[1].startswith(("/usr/", "/lib"))}
    ours = {Path(b[0]).name for b in binaries}
    needed, todo = set(), [n for n in by_name if n not in system or n in ours]
    while todo:
        name = todo.pop()
        if name not in needed:
            needed.add(name)
            todo += [Path(i[0]).name for i in get_imports(by_name[name][1]) if Path(i[0]).name in by_name]
    return [b for b in packed if Path(b[0]).name in needed]


a.binaries = [b for b in a.binaries if wanted(b[0])]
if not WINDOWS:
    a.binaries = still_needed(a.binaries)
a.datas = [d for d in a.datas if wanted(d[0])]
if not WINDOWS:                              # PyInstaller also packs libraries of the build computer
    a.datas += [(f"licenses/system/{f.name}", str(f), "DATA") for f in system_libraries(b[1] for b in a.binaries)]

exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Sloreba" if WINDOWS else "sloreba",
          console=False, icon=str(ROOT / "assets/sloreba.ico") if WINDOWS else None, version=version_file)
coll = COLLECT(exe, a.binaries, a.datas, name="Sloreba")
