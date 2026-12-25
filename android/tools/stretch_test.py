"""Prove that the faster Rubber Band (app/src/main/cpp/fast.h) still sounds like the original, and show what it saves.

    python android/tools/stretch_test.py SONG.raw [SPEED PITCH]        raw 16-bit stereo, 44100 Hz

Needs an emulator that runs (not a phone someone listens to), Android's NDK and numpy.
Builds the original, the version whose decisions are faster, and the one the app has. The second must give the
same bits; the third may differ by rounding: at most -96 dB anywhere, -120 dB on average, and the same length.
"""

import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

ANDROID = Path(__file__).resolve().parents[1]
CPP, BAND = ANDROID / "app/src/main/cpp", ANDROID / "rubberband"
SDK = Path(os.environ.get("ANDROID_HOME") or Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk")
EXE = ".exe" if sys.platform == "win32" else ""
# by name: a phone over wireless debugging counts as an emulator for "adb -e"
ADB = [str(SDK / f"platform-tools/adb{EXE}"), "-s", os.environ.get("ANDROID_SERIAL", "emulator-5554")]
ON = "/data/local/tmp/sloreba"
VERSIONS = {"original": 0, "same bits": 1, "app": 7}
DEFINES = ("ALREADY_CONFIGURED", "USE_BQRESAMPLER=1", "NO_TIMING=1", "NO_THREADING=1", "NO_THREAD_CHECKS=1", "USE_BUILTIN_FFT=1")


def build(to: Path, fast: int) -> None:
    cxx = next((SDK / "ndk").glob(f"*/toolchains/llvm/prebuilt/*/bin/clang++{EXE}"))
    subprocess.run([str(cxx), "--target=x86_64-linux-android26", "-std=c++17", "-O3", "-static-libstdc++", f"-I{BAND}", f"-I{CPP}",
                    *(f"-D{d}" for d in DEFINES), f"-DFAST={fast}", str(BAND / "single/RubberBandSingle.cpp"),
                    str(CPP / "stretch.cpp"), str(ANDROID / "app/src/test/cpp/stretch_test.cpp"), "-o", str(to)], check=True)


def adb(*args: str) -> str:
    return subprocess.run([*ADB, *args], check=True, capture_output=True, text=True).stdout.strip()


def loud(x: float) -> float:
    return 20 * float(np.log10(max(x, 1e-20)))


def main() -> int:
    song, how = Path(sys.argv[1]), sys.argv[2:4] or ["0.85", "0"]
    with tempfile.TemporaryDirectory() as tmp:
        files = [Path(tmp) / f"stretch{fast}" for fast in VERSIONS.values()]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(build, files, VERSIONS.values()))
        adb("shell", f"mkdir -p {ON}")
        adb("push", *map(str, files), f"{ON}/")
        adb("push", str(song), f"{ON}/song.raw")
        sounds = []
        for name, file in zip(VERSIONS, files):
            print(f"{name:10s}", adb("shell", f"cd {ON} && chmod 755 {file.name} && ./{file.name} song.raw out.f32 {' '.join(how)}"))
            adb("pull", f"{ON}/out.f32", f"{file}.f32")
            sounds.append(np.fromfile(f"{file}.f32", np.float32))
        adb("shell", f"rm {ON}/out.f32 {ON}/song.raw")
    first, bits, app = sounds
    if not len(first) == len(bits) == len(app):
        print("NOT THE SAME LENGTH")
        return 1
    apart = np.abs(app - first)
    most, average = loud(float(apart.max())), loud(float(np.sqrt(np.mean(apart.astype(np.float64) ** 2))))
    same, near = np.array_equal(first, bits), most <= -96 and average <= -120
    print("decisions:", "the same bits" if same else "NOT THE SAME BITS")
    print(f"app: {most:.1f} dB apart at most, {average:.1f} dB on average", "" if near else "- TOO MUCH")
    return 0 if same and near else 1


if __name__ == "__main__":
    raise SystemExit(main())
