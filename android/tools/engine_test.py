"""Compare the phone's sound engine with the computer's, sample by sample.

    python android/tools/engine_test.py SONG.raw            raw 16-bit stereo, 44100 Hz

Needs a phone with USB or wireless debugging, the engine_test program on it in /data/local/tmp/sloreba, and
the packages of requirements.txt. Speed with the same key is left out: the phone uses Rubber Band's light mode.
"""

import os
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.dsp import FxChain, Params  # noqa: E402
from src.stream import Reader  # noqa: E402

RATE, FOLDER = 44100, "/data/local/tmp/sloreba"
ADB = os.environ.get("ADB") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Android/Sdk/platform-tools/adb.exe")
CASES = {
    "reverb": Params(reverb=0.4),
    "bass": Params(bass=0.8),
    "underwater": Params(underwater=True),
    "telephone": Params(telephone=True),
    "8D": Params(eightd=True),
    "all of them": Params(reverb=0.7, bass=1.0, underwater=True, telephone=True, eightd=True),
    "vinyl 0.80": Params(speed=0.8, keep_pitch=False),
    "vinyl 1.30 + reverb": Params(speed=1.3, keep_pitch=False, reverb=0.5),
}


def adb(*args: str) -> None:
    subprocess.run([ADB, *args], check=True, stdout=subprocess.DEVNULL)


def computer(audio: np.ndarray, p: Params) -> np.ndarray:
    reader, fx, blocks = Reader(audio, RATE, p), FxChain(RATE, p), []
    fx._bass_db = -1.0                               # the first block already has the filter it should have
    for key, value in (("_uw", p.underwater), ("_tel", p.telephone), ("_pan", p.eightd)):
        setattr(fx, key, float(value))
    while not reader.done:
        blocks.append(fx.process(reader.pull(1024)))
    return np.concatenate(blocks, axis=1)[:, fx.latency:]


def main() -> int:
    song = Path(sys.argv[1])
    audio = np.fromfile(song, np.int16).reshape(-1, 2)[RATE * 4: RATE * 8].T.astype(np.float32) / 32768
    part = song.with_name("part.raw")
    (audio.T * 32768).astype(np.int16).tofile(part)
    adb("push", str(part), f"{FOLDER}/part.raw")
    bad = 0
    for name, p in CASES.items():
        if len(sys.argv) > 2 and name not in sys.argv[2:]:
            continue
        args = [p.speed, p.pitch, int(p.keep_pitch), p.reverb, p.bass, int(p.underwater), int(p.telephone), int(p.eightd)]
        adb("shell", f"cd {FOLDER} && ./engine_test sound part.raw out.raw {RATE} {' '.join(map(str, args))}")
        back = song.with_name("out.raw")
        adb("pull", f"{FOLDER}/out.raw", str(back))
        phone = np.fromfile(back, np.int16).reshape(-1, 2).T / 32768
        mine = computer(audio, p)
        n = min(phone.shape[1], mine.shape[1]) - 2048
        a, b = mine[:, 4096:n], phone[:, 4096:n]     # after the reverb's own start
        apart = 10 * np.log10(np.mean(a ** 2) / max(np.mean((a - b) ** 2), 1e-20))
        steps = float(np.sqrt(np.mean((a - b) ** 2)) * 32768)    # 0.29 is what rounding to 16 bits alone gives
        same = apart >= 60 or steps < 0.5
        bad += not same
        print(f"{name:22s} difference {-apart:6.1f} dB, {steps:5.2f} of the smallest step   {'same' if same else 'NOT THE SAME'}")
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
